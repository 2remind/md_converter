"""화면. 변환은 engine.ConversionRun을 스레드에서 돌리고, 이벤트를 큐로 받아 100ms마다 반영한다.

화면 구성·문구·색은 v1.0.4와 같다(창 제목에 버전만 더함).
"""

import queue
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from mdconv import APP_NAME, __version__
from mdconv.engine import ConversionRun, FileDone, Finished, PageDone
from mdconv.files import add_message, collect_files
from mdconv.updater import check_update, is_safe_url, update_message

FONT = "맑은 고딕"
POLL_MS = 100  # 변환 이벤트를 화면에 반영하는 간격
UPDATE_POLL_MS = 500  # 새 버전 확인 결과를 보는 간격
UPDATE_RETRY_MS = 1000  # 변환 중이면 새 버전 안내를 이만큼 미룬다


def fmt_sec(sec: float) -> str:
    """59.9 → '59초', 65 → '1분 05초'."""
    minutes, seconds = divmod(int(sec), 60)
    return f"{minutes}분 {seconds:02d}초" if minutes else f"{seconds}초"


def short_name(name: str, limit: int = 40) -> str:
    """팝업에 긴 파일 이름이 넘치지 않게 줄인다."""
    return name if len(name) <= limit else name[: limit - 1] + "…"


def progress_fraction(parts: dict[int, float], total: int) -> float:
    """파일마다의 진행 비율(0~1)로 전체 진행 비율을 구한다."""
    if not total:
        return 0.0
    return min(1.0, sum(parts.values()) / total)


class App:
    BG = "#F4F6FA"
    CARD = "#FFFFFF"
    PRIMARY = "#2563EB"
    PRIMARY_DARK = "#1D4ED8"
    TEXT = "#1F2937"
    MUTED = "#6B7280"
    LINE = "#D1D5DB"
    SCALE = 1000  # 진행 막대를 부드럽게 움직이기 위한 눈금

    def __init__(self, root, dnd_files):
        self.root = root
        self.dnd_files = dnd_files
        self.files: list[Path] = []
        self.q: queue.Queue = queue.Queue()  # 변환 스레드 → 화면
        self.busy = False
        self.run: ConversionRun | None = None
        self.cancel_requested = False
        self.pop = None
        self.total = 0
        self.start_time = 0.0
        self.part: dict[int, float] = {}  # 파일 번호 → 진행 비율(0~1)
        self.names: dict[int, str] = {}  # 파일 번호 → 파일 이름
        self.done_n = 0
        self.frac = 0.0
        self.status_text = ""

        root.title(f"{APP_NAME} v{__version__}")
        root.geometry("820x660")
        root.minsize(680, 540)
        root.configure(bg=self.BG)
        # 변환 중에는 진행 창이 입력을 잡고 있어 메인 창을 닫을 수 없다(v1.0.4와 같음). 잡기가 풀린 틈에도 닫히지 않게 한 번 더 막는다.
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._style()
        self._build()
        self._refresh()
        self._start_update_check()

    def _on_close(self):
        if not self.busy:
            self.root.destroy()

    # ----- 새 버전 확인 -----
    def _start_update_check(self):
        """뒤에서 조용히 확인한다(프로그램이 멈추지 않음)."""
        result: queue.Queue = queue.Queue()
        threading.Thread(target=lambda: result.put(check_update(__version__)), daemon=True).start()
        self.root.after(UPDATE_POLL_MS, self._poll_update, result, None)

    def _poll_update(self, result, info):
        # 팝업은 화면(메인) 스레드에서 띄워야 안전하므로 여기서 결과를 받는다
        if info is None:
            try:
                info = result.get_nowait()
            except queue.Empty:
                self.root.after(UPDATE_POLL_MS, self._poll_update, result, None)
                return
            if info is None:
                return
        if self.busy:  # 변환 중에는 방해하지 않고 끝난 뒤에 안내
            self.root.after(UPDATE_RETRY_MS, self._poll_update, result, info)
            return
        self._show_update_popup(info)

    def _show_update_popup(self, info):
        if messagebox.askyesno("업데이트 안내", update_message(__version__, info), parent=self.root):
            if is_safe_url(info.download_url):  # 웹 주소만 연다
                webbrowser.open(info.download_url)

    # ----- 스타일 -----
    def _style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure(".", font=(FONT, 10))
        s.configure("TFrame", background=self.BG)
        s.configure("Card.TFrame", background=self.CARD)
        s.configure("Title.TLabel", background=self.BG, foreground=self.TEXT, font=(FONT, 16, "bold"))
        s.configure("Sub.TLabel", background=self.BG, foreground=self.MUTED)
        s.configure("PopTitle.TLabel", background=self.BG, foreground=self.TEXT, font=(FONT, 12, "bold"))
        s.configure("TButton", background="#E5E7EB", foreground=self.TEXT, borderwidth=0, padding=(14, 8))
        s.map("TButton", background=[("active", "#D1D5DB"), ("disabled", "#F3F4F6")],
              foreground=[("disabled", "#9CA3AF")])
        s.configure("Primary.TButton", background=self.PRIMARY, foreground="white",
                    padding=(18, 11), font=(FONT, 11, "bold"))
        s.map("Primary.TButton", background=[("active", self.PRIMARY_DARK), ("disabled", "#93C5FD")],
              foreground=[("disabled", "white")])
        s.configure("Treeview", background=self.CARD, fieldbackground=self.CARD,
                    foreground=self.TEXT, rowheight=30, borderwidth=0)
        s.configure("Treeview.Heading", background="#EEF2F7", foreground=self.TEXT,
                    font=(FONT, 10, "bold"), relief="flat", padding=(8, 6))
        s.map("Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", self.TEXT)])
        s.configure("Horizontal.TProgressbar", troughcolor="#E5E7EB", background=self.PRIMARY,
                    borderwidth=0, thickness=10)

    # ----- 화면 만들기 -----
    def _build(self):
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=24, pady=(20, 8))
        ttk.Label(top, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text="PDF·HWPX 파일을 아래 창에 끌어다 놓으세요. 여러 개를 한꺼번에 넣어도 됩니다.",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 0))

        # 파일 목록(드롭 영역)
        card = tk.Frame(self.root, bg=self.CARD, highlightthickness=2,
                        highlightbackground=self.LINE, highlightcolor=self.PRIMARY)
        card.pack(fill="both", expand=True, padx=24, pady=8)
        self.card = card

        self.tree = ttk.Treeview(card, columns=("name", "type", "folder"), show="headings",
                                 selectmode="extended")
        self.tree.heading("name", text="파일 이름", anchor="w")
        self.tree.heading("type", text="형식", anchor="w")
        self.tree.heading("folder", text="원본 폴더", anchor="w")
        self.tree.column("name", width=300, anchor="w")
        self.tree.column("type", width=70, anchor="w", stretch=False)
        self.tree.column("folder", width=360, anchor="w")
        sb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        self.placeholder = tk.Label(card, text="📄\n\n여기에 PDF / HWPX 파일을\n끌어다 놓으세요",
                                    bg=self.CARD, fg=self.MUTED, font=(FONT, 13), justify="center")

        # 끌어다 놓기 등록
        for w in (self.root, card, self.tree, self.placeholder):
            w.drop_target_register(self.dnd_files)
            w.dnd_bind("<<Drop>>", self.on_drop)

        # 목록 편집 버튼
        edit = ttk.Frame(self.root)
        edit.pack(fill="x", padx=24, pady=(4, 0))
        self.btn_add = ttk.Button(edit, text="파일 추가", command=self.add_dialog)
        self.btn_del = ttk.Button(edit, text="선택 삭제", command=self.remove_selected)
        self.btn_clear = ttk.Button(edit, text="전체 삭제", command=self.clear_all)
        for b in (self.btn_add, self.btn_del, self.btn_clear):
            b.pack(side="left", padx=(0, 8))
        self.count_label = ttk.Label(edit, text="", style="Sub.TLabel")
        self.count_label.pack(side="right")

        # 저장 버튼
        act = ttk.Frame(self.root)
        act.pack(fill="x", padx=24, pady=(10, 6))
        self.btn_same = ttk.Button(act, text="기존 폴더에 저장하기", style="Primary.TButton",
                                   command=lambda: self.start("same"))
        self.btn_other = ttk.Button(act, text="다른 폴더에 저장하기", style="Primary.TButton",
                                    command=lambda: self.start("other"))
        self.btn_same.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.btn_other.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=self.SCALE)
        self.progress.pack(fill="x", padx=24, pady=(6, 6))

        # 결과 기록
        logf = ttk.Frame(self.root)
        logf.pack(fill="x", padx=24, pady=(0, 18))
        self.log = tk.Text(logf, height=6, bg=self.CARD, fg=self.TEXT, relief="flat",
                           highlightthickness=1, highlightbackground=self.LINE,
                           font=(FONT, 9), state="disabled", wrap="word")
        lsb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="x", expand=True)

    # ----- 기록 -----
    def write_log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ----- 목록 관리 -----
    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, path in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i),
                             values=(path.name, path.suffix.lstrip(".").upper(), str(path.parent)))
        if self.files:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(relx=0.5, rely=0.5, anchor="center")
        self.count_label.configure(text=f"총 {len(self.files)}개")

    def add_paths(self, paths):
        result = collect_files(paths, self.files)
        self.files.extend(result.added)
        self._refresh()
        self.write_log(add_message(result))

    def on_drop(self, event):
        if not self.busy:
            self.add_paths(self.root.tk.splitlist(event.data))
        return event.action

    def add_dialog(self):
        if self.busy:
            return
        paths = filedialog.askopenfilenames(
            title="변환할 파일 선택",
            filetypes=[("PDF / HWPX", "*.pdf *.hwpx"), ("모든 파일", "*.*")])
        if paths:
            self.add_paths(paths)

    def remove_selected(self):
        if self.busy:
            return
        for i in sorted((int(i) for i in self.tree.selection()), reverse=True):
            del self.files[i]
        self._refresh()

    def clear_all(self):
        if self.busy:
            return
        self.files.clear()
        self._refresh()

    # ----- 진행 팝업 -----
    def _open_popup(self, total: int):
        pop = tk.Toplevel(self.root)
        self.pop = pop
        pop.title("변환 진행 중")
        pop.configure(bg=self.BG)
        pop.resizable(False, False)
        pop.transient(self.root)

        # 메인 창 가운데에 띄우기
        w, h = 500, 250
        self.root.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - h) // 2
        pop.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")

        # 창의 X 버튼을 눌러도 '취소'로 처리
        pop.protocol("WM_DELETE_WINDOW", self.request_cancel)

        body = ttk.Frame(pop)
        body.pack(fill="both", expand=True, padx=24, pady=20)

        self.pop_title = ttk.Label(body, text="변환하는 중입니다…", style="PopTitle.TLabel")
        self.pop_title.pack(anchor="w")

        self.pop_file = ttk.Label(body, text="파일을 여는 중…", style="Sub.TLabel")
        self.pop_file.pack(anchor="w", pady=(8, 8))

        # 전체 진행률(쪽 단위로 부드럽게 움직임)
        self.pop_bar = ttk.Progressbar(body, mode="determinate", maximum=self.SCALE, value=0)
        self.pop_bar.pack(fill="x")

        self.pop_count = ttk.Label(body, text=f"완료 0 / {total} 파일  (0%)", style="Sub.TLabel")
        self.pop_count.pack(anchor="w", pady=(6, 0))

        self.pop_time = ttk.Label(body, text="경과 시간 0초", style="Sub.TLabel")
        self.pop_time.pack(anchor="w")

        self.pop_cancel = ttk.Button(body, text="취소", command=self.request_cancel)
        self.pop_cancel.pack(side="bottom", anchor="e", pady=(10, 0))

        pop.grab_set()  # 변환 중에는 메인 창을 건드릴 수 없게
        pop.focus_set()
        self._tick_time()

    def _tick_time(self):
        """경과 시간·남은 시간을 1초마다 갱신한다."""
        if not self.pop:
            return
        elapsed = time.monotonic() - self.start_time
        text = f"경과 시간 {fmt_sec(elapsed)}"
        if self.frac >= 0.03 and elapsed >= 3 and not self.cancel_requested:
            remain = elapsed * (1 - self.frac) / self.frac
            text += f"   ·   남은 시간 약 {fmt_sec(remain)}"
        self.pop_time.configure(text=text)
        self.root.after(1000, self._tick_time)

    def _close_popup(self):
        if self.pop:
            try:
                self.pop.grab_release()
                self.pop.destroy()
            except tk.TclError:
                pass
            self.pop = None

    def request_cancel(self):
        if self.cancel_requested:
            return
        ok = messagebox.askyesno(
            "취소", "변환을 취소할까요?\n\n지금 변환 중인 파일은 중단되고 저장되지 않습니다.\n"
                    "이미 저장된 파일은 그대로 남습니다.",
            parent=self.pop)
        if not ok or not self.busy:  # 묻는 사이에 변환이 끝났으면 할 일이 없다
            return
        self.cancel_requested = True
        if self.run is not None:
            self.run.cancel()
        self.pop_title.configure(text="취소하는 중입니다…")
        self.pop_file.configure(text="잠시만 기다려 주세요.")
        self.pop_cancel.configure(state="disabled")

    # ----- 진행도 갱신 -----
    def _update_progress(self):
        if not self.total:
            return
        self.frac = progress_fraction(self.part, self.total)
        value = self.frac * self.SCALE
        self.progress.configure(value=value)
        if self.pop:
            self.pop_bar.configure(value=value)
            self.pop_count.configure(text=f"완료 {self.done_n} / {self.total} 파일  ({int(self.frac * 100)}%)")
            if not self.cancel_requested:
                self.pop_file.configure(text=self.status_text)

    # ----- 변환 -----
    def _set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_add, self.btn_del, self.btn_clear, self.btn_same, self.btn_other):
            b.configure(state=state)

    def start(self, mode: str):
        if self.busy:
            return
        if not self.files:
            messagebox.showinfo("안내", "변환할 파일을 먼저 추가해 주세요.")
            return
        folder = None
        if mode == "other":
            folder = filedialog.askdirectory(title="저장할 폴더 선택")
            if not folder:
                return
        files = list(self.files)
        self._begin(files)
        self.run = ConversionRun(files, Path(folder) if folder else None, self.q.put)
        threading.Thread(target=self.run.run, daemon=True).start()
        self.root.after(POLL_MS, self._poll)

    def _begin(self, files: list[Path]):
        """변환을 시작할 때 화면 상태를 준비한다."""
        self.total = len(files)
        self.part = {}
        self.names = {i: p.name for i, p in enumerate(files)}
        self.done_n = 0
        self.frac = 0.0
        self.status_text = "파일을 여는 중…"
        self.cancel_requested = False
        self.q = queue.Queue()
        self.start_time = time.monotonic()
        self.progress.configure(maximum=self.SCALE, value=0)
        self._set_busy(True)
        self.write_log(f"─ 변환 시작 ({len(files)}개) ─")
        self._open_popup(len(files))

    def _poll(self):
        if not self._handle_events():
            self.root.after(POLL_MS, self._poll)

    def _handle_events(self) -> bool:
        """쌓인 이벤트를 화면에 반영한다. 변환이 끝났으면 True."""
        finished = None
        try:
            while True:
                event = self.q.get_nowait()
                if isinstance(event, PageDone):
                    if self.part.get(event.file_index, 0) < 1.0:
                        self.part[event.file_index] = event.done / event.total if event.total else 1.0
                        self.status_text = (f"변환 중: {short_name(self.names.get(event.file_index, ''))}"
                                            f"   ({event.done} / {event.total}쪽)")
                elif isinstance(event, FileDone):
                    if event.error is None:
                        self.write_log(f"✔ {event.name} → {event.out_path}")
                    else:
                        self.write_log(f"✘ {event.name} : {event.error}")
                    self.part[event.file_index] = 1.0
                    self.done_n += 1
                    self.status_text = f"방금 끝난 파일: {short_name(event.name)}"
                elif isinstance(event, Finished):
                    finished = event
                    break
        except queue.Empty:
            pass

        self._update_progress()
        if finished is None:
            return False
        self._finish(finished)
        return True

    def _finish(self, f: Finished):
        self.run = None
        if f.fatal:
            self.write_log(f"✘ 변환 엔진 오류: {f.fatal}")
        self._close_popup()
        self._set_busy(False)
        if f.cancelled:
            self.write_log(f"─ 취소됨: 성공 {f.ok}개, 실패 {f.fail}개, 변환 안 함 {f.skipped}개 ─")
            messagebox.showinfo("취소됨",
                                f"변환을 취소했습니다.\n\n성공 {f.ok}개 / 실패 {f.fail}개 / 변환 안 함 {f.skipped}개",
                                parent=self.root)
        else:
            self.write_log(f"─ 완료: 성공 {f.ok}개, 실패 {f.fail}개 "
                           f"(걸린 시간 {fmt_sec(time.monotonic() - self.start_time)}) ─")
            messagebox.showinfo("완료", f"성공 {f.ok}개 / 실패 {f.fail}개", parent=self.root)


def main() -> None:
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
    except ImportError:
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("설치 필요",
                             "tkinterdnd2 가 설치되지 않았습니다.\n\n"
                             "명령 프롬프트에서 아래를 실행해 주세요.\n"
                             "pip install tkinterdnd2 pymupdf4llm")
        return
    root = TkinterDnD.Tk()
    App(root, DND_FILES)
    root.mainloop()
