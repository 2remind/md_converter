"""mdconv.engine: 프로세스 풀 변환, 진행 이벤트, 취소. 실제 프로세스 풀을 쓴다."""

import multiprocessing
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from helpers import P

from mdconv import engine
from mdconv.engine import ConversionRun, FileDone, Finished, PageDone, error_text
from mdconv.errors import ConvertError

ROOT = Path(__file__).parent.parent
NO_TEXT = "추출된 텍스트가 없습니다 (스캔본·이미지 PDF일 수 있음)"


@pytest.fixture(autouse=True)
def no_leftover_processes():
    """어떤 경우에도 run()이 돌아오면 일꾼 프로세스가 남아 있지 않아야 한다."""
    yield
    assert multiprocessing.active_children() == []


def run(files, out_dir=None, cancel_after=None, workers=2):
    events = []

    def emit(e):
        events.append(e)
        if cancel_after and isinstance(e, FileDone) and sum(isinstance(x, FileDone) for x in events) == cancel_after:
            r.cancel()

    r = ConversionRun(files, out_dir, emit, workers=1 if cancel_after else workers)
    r.run()
    return events


def finished(events) -> Finished:
    """Finished는 마지막에 정확히 한 번."""
    assert [e for e in events if isinstance(e, Finished)] == [events[-1]]
    return events[-1]


def file_done(events) -> list[FileDone]:
    return [e for e in events if isinstance(e, FileDone)]


def test_converts_all(make_pdf, make_hwpx):
    files = [make_pdf(["가", "나", "다"], "a.pdf"), make_hwpx(P("본문"))]
    ev = run(files)
    fin = finished(ev)
    assert (fin.ok, fin.fail, fin.skipped, fin.cancelled, fin.fatal) == (2, 0, 0, False, None)
    assert fin.elapsed > 0
    assert [e.done for e in ev if isinstance(e, PageDone) and e.file_index == 0][-1] == 3
    assert (files[0].with_suffix(".md")).read_text(encoding="utf-8").count("\n\n") >= 2
    assert files[1].with_suffix(".md").read_text(encoding="utf-8") == "본문\n"
    assert sorted((e.file_index, e.name, e.out_path, e.error) for e in file_done(ev)) == [
        (0, "a.pdf", files[0].with_suffix(".md"), None),
        (1, files[1].name, files[1].with_suffix(".md"), None),
    ]


def test_split_pdf_keeps_page_order_and_reports_progress(make_pdf):
    """한 PDF가 여러 묶음으로 나뉘어도 쪽 순서대로 합치고, 진행은 파일이 끝나기 전에 전체 쪽까지 간다."""
    pdf = make_pdf([f"page{i:02d}" for i in range(20)], "긴.pdf")
    ev = run([pdf])
    text = pdf.with_suffix(".md").read_text(encoding="utf-8")
    positions = [text.index(f"page{i:02d}") for i in range(20)]
    assert positions == sorted(positions)
    pages = [e for e in ev if isinstance(e, PageDone)]
    assert [e.done for e in pages] == sorted({e.done for e in pages})
    assert pages[-1] == PageDone(0, 20, 20)
    assert ev.index(pages[-1]) < ev.index(file_done(ev)[0])
    assert len(file_done(ev)) == 1


def test_same_stem_to_one_folder(make_pdf, make_hwpx, tmp_path):
    out = tmp_path / "출력"
    out.mkdir()
    (out / "보고서.md").write_text("기존")
    files = [make_pdf(["a"], "보고서.pdf"), make_hwpx(P("b"), name="보고서.hwpx")]
    run(files, out)
    assert sorted(p.name for p in out.iterdir()) == ["보고서 (1).md", "보고서 (2).md", "보고서.md"]
    assert (out / "보고서.md").read_text() == "기존"


def test_bad_files_do_not_block_others(make_pdf, encrypted_pdf, tmp_path):
    fake_hwpx = tmp_path / "옛문서.hwpx"
    fake_hwpx.write_bytes(b"HWP Document File")
    fake_pdf = tmp_path / "가짜.pdf"
    fake_pdf.write_bytes(b"x")
    ev = run([make_pdf(["ok"], "ok.pdf"), encrypted_pdf, fake_hwpx, fake_pdf])
    errs = {e.name: e.error for e in file_done(ev) if e.error}
    assert errs == {
        encrypted_pdf.name: "암호가 걸린 PDF입니다",
        "옛문서.hwpx": "hwpx 형식이 아닙니다 (옛 .hwp 파일이거나 손상된 파일)",
        "가짜.pdf": "PDF 파일을 열 수 없습니다 (손상된 파일일 수 있음)",
    }
    assert all(e.out_path is None for e in file_done(ev) if e.error)
    assert (finished(ev).ok, finished(ev).fail) == (1, 3)


def test_unexpected_error_in_worker_fails_only_that_file(make_pdf, tmp_path):
    """ConvertError가 아닌 예외(깨진 XML)는 종류와 내용을 보여 주고 다른 파일은 계속한다."""
    broken = tmp_path / "깨짐.hwpx"
    with zipfile.ZipFile(broken, "w") as zf:
        zf.writestr("Contents/section0.xml", "<hs:sec")
    ev = run([broken, make_pdf(["ok"], "ok.pdf")], workers=1)
    errs = {e.name: e.error for e in file_done(ev) if e.error}
    assert list(errs) == ["깨짐.hwpx"] and errs["깨짐.hwpx"].startswith("ParseError: ")
    assert (finished(ev).ok, finished(ev).fail, finished(ev).fatal) == (1, 1, None)


def test_save_error_fails_only_that_file(make_hwpx, monkeypatch):
    files = [make_hwpx(P("a"), name="a.hwpx"), make_hwpx(P("b"), name="b.hwpx")]
    real = engine.write_markdown

    def write(path, text):
        if path.name == "a.md":
            raise PermissionError("쓰기 거부")
        real(path, text)

    monkeypatch.setattr(engine, "write_markdown", write)
    ev = run(files, workers=1)
    assert {e.name: e.error for e in file_done(ev)} == {"a.hwpx": "PermissionError: 쓰기 거부", "b.hwpx": None}
    assert (finished(ev).ok, finished(ev).fail) == (1, 1)
    assert files[1].with_suffix(".md").exists()


def test_pdf_without_text_fails_once(make_pdf, make_hwpx):
    """여러 묶음으로 나뉜 PDF의 실패는 파일 하나의 실패다."""
    files = [make_pdf([""] * 6, "빈.pdf"), make_hwpx(P("b"))]
    ev = run(files)
    assert [e.error for e in file_done(ev) if e.file_index == 0] == [NO_TEXT]
    assert (finished(ev).ok, finished(ev).fail) == (1, 1)
    assert not files[0].with_suffix(".md").exists()


@pytest.mark.parametrize("count", [0, 2])
def test_nothing_to_run(tmp_path, count):
    """돌릴 작업이 하나도 없어도 오류 파일을 알리고 정상으로 끝난다."""
    files = [tmp_path / f"없음{i}.pdf" for i in range(count)]
    ev = run(files)
    assert len(file_done(ev)) == count
    fin = finished(ev)
    assert (fin.ok, fin.fail, fin.skipped, fin.cancelled, fin.fatal) == (0, count, 0, False, None)


def test_cancel_keeps_saved_and_counts(make_pdf):
    files = [make_pdf(["p"] * 3, f"{i}.pdf") for i in range(5)]
    ev = run(files, cancel_after=1)
    fin = finished(ev)
    assert fin.cancelled and fin.ok >= 1 and fin.ok + fin.fail + fin.skipped == 5
    assert fin.skipped > 0 and fin.fatal is None
    saved = [f for f in files if f.with_suffix(".md").exists()]
    assert len(saved) == fin.ok
    assert all(f.with_suffix(".md").read_text(encoding="utf-8").strip() for f in saved)


def test_cancel_before_run(make_pdf, make_hwpx):
    files = [make_pdf(["a"], "a.pdf"), make_hwpx(P("b"))]
    ev = []
    r = ConversionRun(files, None, ev.append, workers=2)
    r.cancel()
    r.run()
    fin = finished(ev)
    assert (fin.ok, fin.fail, fin.skipped, fin.cancelled) == (0, 0, 2, True)
    assert not any(f.with_suffix(".md").exists() for f in files)


def test_cancel_from_other_thread_stops_in_the_middle_of_a_file(make_pdf):
    pdf = make_pdf(["p"] * 80, "긴.pdf")
    ev = []
    started = threading.Event()

    def emit(e):
        ev.append(e)
        if isinstance(e, PageDone):
            started.set()

    r = ConversionRun([pdf], None, emit, workers=2)
    thread = threading.Thread(target=r.run)
    thread.start()
    assert started.wait(60)
    r.cancel()
    thread.join(60)
    assert not thread.is_alive()
    fin = finished(ev)
    assert (fin.ok, fin.fail, fin.skipped, fin.cancelled, fin.fatal) == (0, 0, 1, True, None)
    assert not file_done(ev) and not pdf.with_suffix(".md").exists()


def test_unexpected_engine_error_still_finishes(make_pdf):
    """진행 알림을 받는 쪽에서 예외가 나는 것처럼 예상 못 한 일이 생겨도 Finished로 끝난다."""
    files = [make_pdf(["p"] * 40, "긴.pdf")]
    ev = []

    def emit(e):
        if isinstance(e, PageDone):
            raise RuntimeError("고장")
        ev.append(e)

    ConversionRun(files, None, emit, workers=2).run()
    fin = finished(ev)
    assert (fin.ok, fin.fail, fin.skipped, fin.fatal) == (0, 0, 1, "RuntimeError: 고장")
    assert not files[0].with_suffix(".md").exists()


def test_error_text():
    assert error_text(ConvertError("암호가 걸린 PDF입니다")) == "암호가 걸린 PDF입니다"
    assert error_text(ValueError("x")) == "ValueError: x"


def _python(code: str) -> str:
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def test_import_is_light():
    code = (
        "import sys, mdconv.engine;"
        "print([m for m in ('pymupdf4llm', 'onnxruntime', 'tkinter') if m in sys.modules])"
    )
    assert _python(code) == "[]"


def test_missing_output_streams_are_replaced():
    """창 모드 exe에는 stdout·stderr가 없다. 일꾼 프로세스에서도 무거운 모듈보다 먼저 채워야 한다."""
    code = (
        "import sys; sys.stdout = sys.stderr = None;"
        "import mdconv;"
        "sys.__stdout__.write(str(sys.stdout is not None and sys.stderr is not None))"
    )
    assert _python(code) == "True"
