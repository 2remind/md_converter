"""화면. 변환은 engine.ConversionRun을 스레드에서 돌리고, 이벤트를 큐로 받아 100ms마다 반영한다.

화면 구성은 화면 설계서(2026-12-27) 5.5절, 색·모양값은 theme.py에 있다.
"""

import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from mdconv import APP_NAME, __version__, settings, theme
from mdconv.engine import ConversionRun, FileDone, Finished, PageDone
from mdconv.files import add_message, collect_files

# 창 아이콘. exe에서는 압축을 푼 임시 폴더에 있다
ICON = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "md_converter.ico"
POLL_MS = 100  # 변환 이벤트를 화면에 반영하는 간격
EMPTY_HINT = "PDF·HWPX 파일을 여기에 끌어다 놓으세요. 여러 개를 한꺼번에 넣어도 됩니다."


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
        root.iconbitmap(default=str(ICON))  # 진행 창에도 같은 아이콘이 붙는다
        k = self.k = theme.scale(root)
        root.geometry(f"{round(820 * k)}x{round(610 * k)}")
        root.minsize(round(680 * k), round(540 * k))
        # 변환 중에는 진행 창이 입력을 잡고 있어 메인 창을 닫을 수 없다(v1.0.4와 같음). 잡기가 풀린 틈에도 닫히지 않게 한 번 더 막는다.
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        appearance = settings.load_appearance(settings.settings_file())
        theme.set_mode(appearance)
        theme.paint(root, bg=theme.BG)
        theme.on_change(root, lambda: theme.style(root))
        self._build(appearance)
        self._refresh()
        theme.on_change(root, lambda: theme.dark_titlebar(root))
        theme.watch(root)

    def _on_close(self):
        if not self.busy:
            self.root.destroy()

    # ----- 화면 만들기 -----
    def _build(self, appearance: str):
        def px(value):
            return round(value * self.k)

        side = px(20)
        # 파일 목록(드롭 영역). 선은 배율과 상관없이 1px이다
        card = tk.Frame(self.root)
        theme.paint(card, bg=theme.LINE)
        self.card = card

        self.tree = ttk.Treeview(card, columns=("name", "type", "folder"), show="headings",
                                 selectmode="extended", height=1)
        self.tree.heading("name", text="파일 이름", anchor="w")
        self.tree.heading("type", text="형식", anchor="w")
        self.tree.heading("folder", text="원본 폴더", anchor="w")
        self.tree.column("name", width=px(300), anchor="w")
        self.tree.column("type", width=px(70), anchor="w", stretch=False)
        self.tree.column("folder", width=px(360), anchor="w")
        sb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(0, 1), pady=1)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        self.placeholder = tk.Label(card, text=EMPTY_HINT, font=(theme.FONT, 9), justify="center",
                                    wraplength=px(560))
        theme.paint(self.placeholder, bg=theme.BG, fg=theme.SUB)

        # 끌어다 놓기 등록
        for w in (self.root, card, self.tree, self.placeholder):
            w.drop_target_register(self.dnd_files)
            w.dnd_bind("<<Drop>>", self.on_drop)

        # 목록 편집 버튼과 저장 버튼
        act = ttk.Frame(self.root)
        self.btn_add = ttk.Button(act, text="파일 추가", command=self.add_dialog)
        self.btn_del = ttk.Button(act, text="선택 삭제", command=self.remove_selected)
        self.btn_clear = ttk.Button(act, text="전체 삭제", command=self.clear_all)
        self.count_label = ttk.Label(act, text="", style="Sub.TLabel")
        self.btn_other = ttk.Button(act, text="다른 폴더에 저장하기", command=lambda: self.start("other"))
        self.btn_same = ttk.Button(act, text="기존 폴더에 저장하기", style="Primary.TButton",
                                   command=lambda: self.start("same"))
        self.btn_same.pack(side="right")
        self.btn_other.pack(side="right", padx=(0, px(6)), fill="y")
        for b in (self.btn_add, self.btn_del, self.btn_clear):
            b.pack(side="left", padx=(0, px(6)))
        self.count_label.pack(side="left", padx=(px(2), 0))

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=self.SCALE)

        # 결과 기록
        logf = tk.Frame(self.root)
        theme.paint(logf, bg=theme.LINE)
        self.log = tk.Text(logf, height=6, width=1, relief="flat", borderwidth=0, highlightthickness=0,
                           padx=px(6), pady=px(4), font=(theme.FONT, 9), state="disabled", wrap="word")
        theme.paint(self.log, bg=theme.BG, fg=theme.TEXT, selectbackground=theme.ACCENT,
                    inactiveselectbackground=theme.ACCENT)
        self.log.configure(selectforeground=theme.WHITE)
        lsb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y", padx=(0, 1), pady=1)
        self.log.pack(side="left", fill="x", expand=True, padx=(1, 0), pady=1)

        # 화면 밝기 버튼. 아래쪽 왼편
        foot = ttk.Frame(self.root)
        self.btn_mode = theme.ModeButton(foot, appearance, command=self.set_appearance)
        self.btn_mode.pack(side="left")

        # 아래쪽부터 놓아, 창이 작으면 파일 목록이 먼저 줄게 한다
        foot.pack(side="bottom", fill="x", padx=side, pady=(px(10), px(16)))
        logf.pack(side="bottom", fill="x", padx=side)
        self.progress.pack(side="bottom", fill="x", padx=side, pady=px(10))
        act.pack(side="bottom", fill="x", padx=side, pady=(px(10), 0))
        card.pack(fill="both", expand=True, padx=side, pady=(side, 0))

    def set_appearance(self, mode: str):
        settings.save_appearance(settings.settings_file(), mode)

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
        theme.paint(pop, bg=theme.BG)
        pop.resizable(False, False)
        pop.transient(self.root)

        # 메인 창 가운데에 띄우기
        # 창의 X 버튼을 눌러도 '취소'로 처리
        pop.protocol("WM_DELETE_WINDOW", self.request_cancel)

        body = ttk.Frame(pop)
        body.pack(fill="both", expand=True, padx=round(24 * self.k), pady=round(20 * self.k))

        self.pop_title = ttk.Label(body, text="변환하는 중입니다…", style="PopTitle.TLabel")
        self.pop_title.pack(anchor="w")

        self.pop_file = ttk.Label(body, text="파일을 여는 중…", style="Sub.TLabel",
                                  wraplength=round(450 * self.k))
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

        # 메인 창 가운데에 띄우기. 배율이 커서 내용이 넘치면 그만큼 높인다
        self.root.update_idletasks()
        w, h = round(500 * self.k), max(round(250 * self.k), pop.winfo_reqheight())
        x = self.root.winfo_x() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - h) // 2
        pop.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        theme.on_change(pop, lambda: theme.dark_titlebar(pop))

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
