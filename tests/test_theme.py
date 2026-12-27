import tkinter as tk
from tkinter import ttk

import pytest
from tkinterdnd2 import DND_FILES, TkinterDnD

from mdconv import settings, theme
from mdconv.ui import App
from tests.helpers import P


@pytest.fixture
def app(tk_root):
    window = tk.Toplevel(tk_root)
    window.attributes("-alpha", 0.0)
    try:
        yield App(window, DND_FILES)
    finally:
        window.destroy()


def look(widget, option, state=()):
    style = ttk.Style(widget)
    return str(style.lookup(widget.cget("style") or widget.winfo_class(), option, state))


# 시험은 main을 거치지 않고 창을 만들므로, 만들기만 해도 모양값이 적용돼야 한다
def test_window_uses_white_buttons_and_one_accent(app):
    assert look(app.btn_add, "background") == theme.BG[0]
    assert look(app.btn_add, "bordercolor") == theme.LINE[0]
    assert look(app.btn_other, "background") == theme.BG[0]
    assert look(app.btn_same, "background") == theme.ACCENT[0]
    assert look(app.btn_same, "background", ["disabled"]) == theme.LINE[0]
    assert str(ttk.Style(app.root).lookup("Treeview.Heading", "background")) == theme.HEAD_BG[0]
    assert app.placeholder.cget("text").startswith("PDF·HWPX 파일을 여기에 끌어다 놓으세요.")


def test_mode_button_cycles_recolors_and_remembers(app):
    assert app.btn_mode.mode == "system" and app.btn_mode.tip_text() == "화면 밝기: 시스템 설정"
    seen = []
    for _ in range(3):
        app.btn_mode.invoke()
        app.root.update()
        seen.append((app.btn_mode.mode, settings.load_appearance(settings.settings_file()),
                     app.log.cget("bg")))
    assert seen == [("light", "light", theme.BG[0]), ("dark", "dark", theme.BG[1]),
                    ("system", "system", theme.BG[0])]


def test_saved_mode_is_applied_on_start(tk_root):
    settings.save_appearance(settings.settings_file(), "dark")
    window = tk.Toplevel(tk_root)
    window.withdraw()
    try:
        app = App(window, DND_FILES)
        assert app.btn_mode.mode == "dark" and window.cget("bg") == theme.BG[1]
    finally:
        window.destroy()


def test_every_widget_follows_dark_mode_while_running(app, tmp_path):
    app._begin([tmp_path / "a.pdf"])
    theme.set_mode("dark")
    app.root.update()
    for widget in (app.root, app.pop):
        assert widget.cget("bg") == theme.BG[1]
    for widget in (app.log, app.placeholder, app.btn_mode):
        assert widget.cget("bg") == theme.BG[1]
    assert app.card.cget("bg") == theme.LINE[1]
    assert look(app.btn_add, "background") == theme.BG[1]
    assert look(app.pop_cancel, "background") == theme.BG[1]
    assert str(ttk.Style(app.root).lookup("Treeview", "fieldbackground")) == theme.BG[1]
    assert str(ttk.Style(app.root).lookup("TFrame", "background")) == theme.BG[1]
    app._close_popup()


def test_system_mode_follows_windows_setting(tk_root, monkeypatch):
    monkeypatch.setattr(theme, "POLL_MS", 10)
    window = tk.Toplevel(tk_root)
    window.withdraw()
    try:
        app = App(window, DND_FILES)
        assert window.cget("bg") == theme.BG[0]
        monkeypatch.setattr(theme, "system_dark", lambda: True)
        window.after(200, window.quit)
        window.mainloop()
        assert window.cget("bg") == theme.BG[1] and app.log.cget("bg") == theme.BG[1]
    finally:
        window.destroy()


def test_bad_settings_file_means_system(tmp_path):
    path = tmp_path / "config.json"
    for text in ("", "[1]", '{"appearance": "pink"}', "{"):
        path.write_text(text, encoding="utf-8")
        assert settings.load_appearance(path) == "system"
    assert settings.load_appearance(tmp_path / "없음.json") == "system"


@pytest.mark.parametrize("dpi_scale", [1.0, 1.5])
def test_buttons_stay_inside_smallest_window(tk_root, make_hwpx, dpi_scale):
    before = float(tk_root.tk.call("tk", "scaling"))
    tk_root.tk.call("tk", "scaling", dpi_scale * 96 / 72)
    window = tk.Toplevel(tk_root)
    window.attributes("-alpha", 0.0)
    try:
        app = App(window, DND_FILES)
        app.add_paths([make_hwpx(P("x"), "가" * 100 + ".hwpx")])
        window.geometry("%dx%d" % window.minsize())
        window.update()
        right = window.winfo_rootx() + window.winfo_width()
        bottom = window.winfo_rooty() + window.winfo_height()
        for widget in (app.btn_add, app.btn_del, app.btn_clear, app.count_label, app.btn_other,
                       app.btn_same, app.log, app.btn_mode):
            assert widget.winfo_width() >= widget.winfo_reqwidth() or widget is app.log
            assert widget.winfo_height() >= widget.winfo_reqheight()
            assert widget.winfo_rootx() + widget.winfo_width() <= right
            assert widget.winfo_rooty() + widget.winfo_height() <= bottom
        app._begin([app.files[0]])
        app.pop.update()
        assert app.pop_cancel.winfo_rooty() + app.pop_cancel.winfo_height() <= (
            app.pop.winfo_rooty() + app.pop.winfo_height())
        app._close_popup()
    finally:
        window.destroy()
        tk_root.tk.call("tk", "scaling", before)
