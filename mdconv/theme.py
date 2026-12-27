"""화면의 색·모양값(화면 설계서 4절). 색은 다른 프로그램의 theme.py와 같고, 위젯은 tkinter·ttk를 쓴다."""

import ctypes
import math
import tkinter as tk
from tkinter import ttk

from mdconv.settings import APPEARANCES as MODES  # 누를 때마다 이 순서로 돈다

FONT = "맑은 고딕"
# (밝은 화면, 어두운 화면)
BG = ("#ffffff", "#202124")
LINE = ("#b4b9bf", "#4a4f55")
HEAD_BG = ("#ddebf7", "#2b3a4a")
ACCENT = ("#1f5a94", "#2f74b5")
ACCENT_HOVER = ("#174572", "#28649c")
TEXT = ("#1a1a1a", "#e8e8e8")
SUB = ("#5c6167", "#a6abb1")
HOVER = ("#eef3f8", "#2c3136")
DISABLED = ("#8a9097", "#6b7076")
TRACK = ("#e4e7ea", "#34383d")
WHITE = "#ffffff"

MODE_NAMES = {"system": "시스템 설정", "light": "밝게", "dark": "어둡게"}
BUTTON_H = 28
POLL_MS = 1000  # '시스템 설정'일 때 Windows 설정이 바뀌었는지 보는 간격

_mode = "system"
_dark = False
_listeners: dict = {}  # 위젯 → 화면 밝기가 바뀔 때 부를 함수들


def system_dark() -> bool:
    """Windows의 '앱 모드'가 어둡게인지."""
    try:
        import winreg

        path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except (ImportError, OSError):
        return False


def pick(color) -> str:
    """지금 화면 밝기에 맞는 색 하나."""
    return color if isinstance(color, str) else color[_dark]


def scale(widget: tk.Misc) -> float:
    """픽셀로 적는 크기에 곱할 화면 배율. 글꼴(pt)과 같은 비율로 커진다."""
    return widget.winfo_fpixels("1i") / 96


def set_mode(mode: str) -> None:
    global _mode
    _mode = mode if mode in MODES else "system"
    refresh()


def refresh() -> None:
    """화면 밝기를 다시 정하고, 달라졌으면 모두 다시 칠한다."""
    global _dark
    dark = system_dark() if _mode == "system" else _mode == "dark"
    if dark == _dark:
        return
    _dark = dark
    for callbacks in list(_listeners.values()):
        for callback in callbacks:
            callback()


def on_change(widget: tk.Misc, callback) -> None:
    """callback을 지금 한 번 부르고, 화면 밝기가 바뀔 때마다 다시 부른다. widget이 없어지면 그만둔다."""
    if widget not in _listeners:
        _listeners[widget] = []

        def forget(event):
            if event.widget is widget:
                _listeners.pop(widget, None)

        widget.bind("<Destroy>", forget, add="+")
    _listeners[widget].append(callback)
    callback()


def paint(widget: tk.Misc, **colors) -> None:
    """tk 위젯에 색을 칠하고, 화면 밝기가 바뀌면 다시 칠한다."""
    on_change(widget, lambda: widget.configure(**{key: pick(value) for key, value in colors.items()}))


def dark_titlebar(window: tk.Misc) -> None:
    """창의 제목줄도 화면 밝기에 맞춘다."""
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(_dark)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def watch(window: tk.Misc) -> None:
    """'시스템 설정'일 때 실행 중에 바뀌는 Windows 설정을 따라간다."""
    job = None

    def tick():
        nonlocal job
        if _mode == "system":
            refresh()
        job = window.after(POLL_MS, tick)

    def stop(event):
        if event.widget is window and job is not None:
            window.after_cancel(job)

    window.bind("<Destroy>", stop, add="+")
    tick()


def style(widget: tk.Misc) -> None:
    """ttk 모양값을 지금 화면 밝기로 정한다. 'clam' 테마라야 테두리와 표 머리글 색을 바꿀 수 있다."""
    s = ttk.Style(widget)
    s.theme_use("clam")
    k = scale(widget)
    bg, line, text = pick(BG), pick(LINE), pick(TEXT)
    accent, hover = pick(ACCENT), pick(ACCENT_HOVER)

    def px(value):
        return round(value * k)

    s.configure(".", font=(FONT, 10), background=bg, foreground=text, bordercolor=line, focuscolor=accent)
    s.configure("TFrame", background=bg)
    s.configure("TLabel", background=bg, foreground=text)
    s.configure("Sub.TLabel", foreground=pick(SUB), font=(FONT, 9))
    s.configure("PopTitle.TLabel", font=(FONT, 11, "bold"))

    s.configure("TButton", background=bg, foreground=text, bordercolor=line, lightcolor=bg, darkcolor=bg,
                relief="solid", borderwidth=1, width=0, padding=(px(10), px(2)), anchor="center")
    s.map("TButton", background=[("disabled", bg), ("pressed", pick(HOVER)), ("active", pick(HOVER))],
          foreground=[("disabled", pick(DISABLED))], bordercolor=[("disabled", line)],
          lightcolor=[("pressed", pick(HOVER)), ("active", pick(HOVER))],
          darkcolor=[("pressed", pick(HOVER)), ("active", pick(HOVER))])
    # 한 화면에 하나 두는 강조색 버튼. 쓸 수 없을 때는 회색 바탕에 흰 글자
    states = [("disabled", line), ("pressed", hover), ("active", hover)]
    s.configure("Primary.TButton", background=accent, foreground=WHITE, bordercolor=accent, lightcolor=accent,
                darkcolor=accent, focuscolor=WHITE, font=(FONT, 10, "bold"), padding=(px(14), px(5)))
    s.map("Primary.TButton", foreground=[("disabled", WHITE)], background=states, bordercolor=states,
          lightcolor=states, darkcolor=states)

    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # 테두리는 바깥 틀이 그린다
    s.configure("Treeview", background=bg, fieldbackground=bg, foreground=text, borderwidth=0,
                rowheight=px(28))
    s.map("Treeview", background=[("selected", accent)], foreground=[("selected", WHITE)])
    head = pick(HEAD_BG)
    s.configure("Treeview.Heading", background=head, foreground=text, relief="flat", bordercolor=line,
                lightcolor=head, darkcolor=head, font=(FONT, 10, "bold"), padding=(px(8), px(4)))
    s.map("Treeview.Heading", background=[("active", head)])

    s.configure("Horizontal.TProgressbar", troughcolor=pick(TRACK), background=accent, borderwidth=0,
                bordercolor=pick(TRACK), lightcolor=accent, darkcolor=accent, thickness=px(8))
    s.configure("Vertical.TScrollbar", troughcolor=bg, background=line, bordercolor=bg, lightcolor=line,
                darkcolor=line, arrowcolor=pick(SUB), gripcount=0, arrowsize=px(12))
    s.map("Vertical.TScrollbar", background=[("disabled", bg), ("active", pick(SUB))],
          lightcolor=[("disabled", bg), ("active", pick(SUB))],
          darkcolor=[("disabled", bg), ("active", pick(SUB))], arrowcolor=[("disabled", line)])


class ModeButton(tk.Canvas):
    """누를 때마다 시스템 설정 → 밝게 → 어둡게로 바꾸는 그림 버튼."""

    def __init__(self, master, mode: str, command=None):
        self.scale_factor = scale(master)
        size = round(BUTTON_H * self.scale_factor)
        super().__init__(master, width=size, height=size, highlightthickness=0, borderwidth=0,
                         cursor="hand2", takefocus=1)
        self.mode = mode if mode in MODES else "system"
        self.command = command
        self._hover = False
        self._tip = None
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.bind(event, lambda e: self.invoke())
        for event, hover in (("<Enter>", True), ("<Leave>", False), ("<FocusIn>", True), ("<FocusOut>", False)):
            self.bind(event, lambda e, value=hover: self._set_hover(value))
        on_change(self, self.redraw)

    def invoke(self) -> None:
        self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
        set_mode(self.mode)
        self.redraw()
        if self._tip is not None:
            self._set_hover(True)
        if self.command is not None:
            self.command(self.mode)

    def tip_text(self) -> str:
        return f"화면 밝기: {MODE_NAMES[self.mode]}"

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
        if hover:       # 그림만으로는 알기 어려우므로 위에 이름을 띄운다
            top, k = self.winfo_toplevel(), self.scale_factor
            self._tip = tk.Label(top, text=self.tip_text(), font=(FONT, 9), bg=pick(HEAD_BG), fg=pick(TEXT))
            x = self.winfo_rootx() - top.winfo_rootx()
            y = self.winfo_rooty() - top.winfo_rooty()
            self._tip.place(x=x, y=y - round(26 * k), width=round(140 * k), height=round(22 * k))
        self.redraw()

    def redraw(self) -> None:
        k = self.scale_factor
        back, ink = pick(HOVER if self._hover else BG), pick(TEXT)
        self.configure(bg=back)
        self.delete("all")

        def s(*points):
            return [p * k for p in points]

        width = max(1, round(1.5 * k))
        size = round(BUTTON_H * k)
        self.create_rectangle(0, 0, size - 1, size - 1, outline=pick(LINE))
        if self.mode == "system":       # 모니터
            self.create_rectangle(*s(6, 7, 22, 18), outline=ink, width=width)
            self.create_line(*s(14, 18, 14, 21), fill=ink, width=width)
            self.create_line(*s(10, 22, 18, 22), fill=ink, width=width)
        elif self.mode == "light":      # 해
            self.create_oval(*s(10, 10, 18, 18), outline=ink, width=width)
            for i in range(8):
                dx, dy = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
                self.create_line(*s(14 + 6.5 * dx, 14 + 6.5 * dy, 14 + 9 * dx, 14 + 9 * dy), fill=ink, width=width)
        else:                           # 초승달
            self.create_oval(*s(7, 7, 21, 21), fill=ink, outline="")
            self.create_oval(*s(12, 4, 25, 17), fill=back, outline="")
