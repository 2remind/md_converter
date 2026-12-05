import tkinter as tk

import pytest
from tkinterdnd2 import DND_FILES, TkinterDnD

from mdconv import __version__
from mdconv import ui
from mdconv.engine import FileDone, Finished, PageDone
from mdconv.ui import App, fmt_sec, progress_fraction, short_name
from tests.helpers import P


def test_fmt_sec():
    assert (fmt_sec(59.9), fmt_sec(65)) == ("59초", "1분 05초")


def test_short_name():
    assert short_name("가" * 41) == "가" * 39 + "…" and short_name("abc") == "abc"


def test_progress_fraction():
    assert progress_fraction({0: 1.0, 1: 0.5}, 4) == 0.375


def test_progress_fraction_no_files_and_overflow():
    assert progress_fraction({}, 0) == 0.0
    assert progress_fraction({0: 1.0, 1: 1.0}, 1) == 1.0


@pytest.fixture(scope="module")
def tk_root():
    # Tk를 여러 번 새로 만들면 가끔 Tcl 초기화가 실패하므로(tcl_findLibrary) 하나만 만들어 같이 쓴다
    root = TkinterDnD.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def app(tk_root, monkeypatch):
    # 테스트에서는 인터넷으로 새 버전을 확인하지 않는다
    monkeypatch.setattr(ui, "check_update", lambda current: None)
    window = tk.Toplevel(tk_root)
    window.withdraw()
    try:
        yield App(window, DND_FILES)
    finally:
        window.destroy()


def log_text(app) -> str:
    return app.log.get("1.0", "end")


def test_app_smoke(app, make_hwpx):
    assert app.root.title() == f"MD 변환 도우미 v{__version__}"
    app.add_paths([make_hwpx(P("x"))])
    assert app.count_label.cget("text") == "총 1개" and len(app.tree.get_children()) == 1


def test_list_rows_and_log(app, make_hwpx, tmp_path):
    path = make_hwpx(P("x"), "가.hwpx")
    (tmp_path / "옛.hwp").write_bytes(b"")
    app.add_paths([path, path, tmp_path / "옛.hwp"])
    assert app.tree.item("0", "values") == ("가.hwpx", "HWPX", str(tmp_path))
    assert "1개 추가 / 이미 있는 파일 1개 제외 / 옛 .hwp 파일 1개 제외" in log_text(app)
    assert app.count_label.cget("text") == "총 1개"


def test_drop_adds_files_unless_busy(app, make_hwpx, tmp_path):
    folder = tmp_path / "빈 칸 폴더"
    folder.mkdir()
    a = make_hwpx(P("x"), "가.hwpx")
    b = make_hwpx(P("y"), "빈 칸 폴더/나.hwpx")
    event = type("E", (), {"data": f"{{{b}}} {{{a}}}", "action": "copy"})()  # Tcl 목록
    assert app.on_drop(event) == "copy"
    assert app.files == [b, a]
    app._begin(list(app.files))
    app.clear_all()
    c = make_hwpx(P("z"), "다.hwpx")
    event.data = f"{{{c}}}"
    assert app.on_drop(event) == "copy"
    assert app.files == [b, a]


def test_remove_selected_and_clear(app, make_hwpx):
    paths = [make_hwpx(P("x"), f"{n}.hwpx") for n in "abc"]
    app.add_paths(paths)
    app.tree.selection_set(("0", "2"))
    app.remove_selected()
    assert app.files == [paths[1]]
    app.clear_all()
    assert app.files == [] and app.count_label.cget("text") == "총 0개"


def test_start_without_files_shows_notice(app, monkeypatch):
    shown = []
    monkeypatch.setattr(ui.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    app.start("same")
    assert shown == [("안내", "변환할 파일을 먼저 추가해 주세요.")]
    assert not app.busy


def test_start_other_cancelled_folder_does_nothing(app, make_hwpx, monkeypatch):
    app.add_paths([make_hwpx(P("x"))])
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **k: "")
    app.start("other")
    assert not app.busy and app.pop is None


def test_events_update_log_progress_and_finish(app, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(ui.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    app._begin([tmp_path / "a.pdf", tmp_path / "b.hwpx"])
    assert app.busy and str(app.btn_add.cget("state")) == "disabled"
    assert app.pop_count.cget("text") == "완료 0 / 2 파일  (0%)"
    app.q.put(PageDone(0, 1, 4))
    app._handle_events()
    assert app.pop_file.cget("text") == "변환 중: a.pdf   (1 / 4쪽)"
    assert app.pop_count.cget("text") == "완료 0 / 2 파일  (12%)"
    app.q.put(FileDone(0, "a.pdf", tmp_path / "a.md", None))
    app.q.put(FileDone(1, "b.hwpx", None, "추출된 텍스트가 없습니다"))
    app._handle_events()
    assert app.pop_file.cget("text") == "방금 끝난 파일: b.hwpx"
    assert app.pop_count.cget("text") == "완료 2 / 2 파일  (100%)"
    app.q.put(Finished(ok=1, fail=1, skipped=0, cancelled=False, elapsed=1.0, fatal=None))
    app._handle_events()
    text = log_text(app)
    assert "─ 변환 시작 (2개) ─" in text
    assert f"✔ a.pdf → {tmp_path / 'a.md'}" in text
    assert "✘ b.hwpx : 추출된 텍스트가 없습니다" in text
    assert "─ 완료: 성공 1개, 실패 1개 (걸린 시간 0초) ─" in text
    assert shown == [("완료", "성공 1개 / 실패 1개")]
    assert not app.busy and app.pop is None and str(app.btn_add.cget("state")) == "normal"


def test_cancelled_finish_and_fatal(app, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(ui.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    app._begin([tmp_path / "a.pdf", tmp_path / "b.pdf"])
    app.q.put(Finished(ok=0, fail=0, skipped=2, cancelled=True, elapsed=1.0, fatal="RuntimeError: x"))
    app._handle_events()
    text = log_text(app)
    assert "✘ 변환 엔진 오류: RuntimeError: x" in text
    assert "─ 취소됨: 성공 0개, 실패 0개, 변환 안 함 2개 ─" in text
    assert shown == [("취소됨", "변환을 취소했습니다.\n\n성공 0개 / 실패 0개 / 변환 안 함 2개")]


def test_request_cancel_asks_then_cancels(app, monkeypatch, tmp_path):
    answers = iter([False, True])
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *a, **k: next(answers))
    app._begin([tmp_path / "a.pdf"])
    cancelled = []
    app.run = type("R", (), {"cancel": lambda self: cancelled.append(1)})()
    app.request_cancel()
    assert cancelled == [] and str(app.pop_cancel.cget("state")) != "disabled"
    app.request_cancel()
    assert cancelled == [1]
    assert app.pop_title.cget("text") == "취소하는 중입니다…"
    assert app.pop_file.cget("text") == "잠시만 기다려 주세요."
    assert str(app.pop_cancel.cget("state")) == "disabled"
    app.request_cancel()  # 이미 취소했으면 다시 묻지 않는다
    assert cancelled == [1]


def test_busy_blocks_list_editing(app, make_hwpx, tmp_path):
    path = make_hwpx(P("x"))
    app.add_paths([path])
    app._begin([path])
    app.clear_all()
    app.remove_selected()
    app.add_dialog()
    assert app.files == [path]


def test_real_conversion_end_to_end(app, make_hwpx, make_pdf, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(ui.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **k: str(out))
    app.add_paths([make_hwpx(P("안녕")), make_pdf(["첫 쪽", "둘째 쪽"], "문서.pdf")])
    app.start("other")
    while app.busy:
        app.root.update()
    assert shown == [("완료", "성공 2개 / 실패 0개")]
    assert sorted(p.name for p in out.iterdir()) == sorted(["문서.md", "문서 (1).md"])


def test_save_next_to_originals(app, make_hwpx, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(ui.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    path = make_hwpx(P("안녕"))
    app.add_paths([path])
    app.start("same")
    while app.busy:
        app.root.update()
    assert shown == [("완료", "성공 1개 / 실패 0개")]
    assert (tmp_path / "문서.md").read_text(encoding="utf-8") == "안녕\n"


def test_update_popup_opens_only_https(app, monkeypatch):
    from mdconv.updater import UpdateInfo

    opened = []
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(ui.webbrowser, "open", opened.append)
    app._show_update_popup(UpdateInfo("9.0.0", "http://x", ""))
    app._show_update_popup(UpdateInfo("9.0.0", "https://x", ""))
    assert opened == ["https://x"]


def test_update_popup_waits_until_not_busy(app, monkeypatch, tmp_path):
    from mdconv.updater import UpdateInfo

    shown = []
    monkeypatch.setattr(app, "_show_update_popup", shown.append)
    info = UpdateInfo("9.0.0", "https://x", "")
    app.busy = True
    app._poll_update(None, info)
    assert shown == []
    app.busy = False
    app._poll_update(None, info)
    assert shown == [info]
