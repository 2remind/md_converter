"""mdconv.pdf: PDF 쪽수, 쪽 묶음 변환, 합치기, onnx 스레드 제한."""

import os
import subprocess
import sys
from pathlib import Path

import onnxruntime
import pymupdf
import pytest

from mdconv.errors import Cancelled, ConvertError
from mdconv.pdf import PdfPart, convert_pages, join_parts, limit_ai_threads, pdf_page_count

limit_ai_threads()  # 스레드 제한은 pymupdf4llm을 불러오기 전에 걸어야 한다

import pymupdf4llm  # noqa: E402


def test_import_is_light():
    """모듈을 불러오는 것만으로는 pymupdf4llm·onnxruntime·tkinter가 따라오지 않아야 한다."""
    code = (
        "import sys, mdconv.pdf;"
        "print([m for m in ('pymupdf4llm', 'onnxruntime', 'tkinter') if m in sys.modules])"
    )
    root = Path(__file__).parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


def test_page_count(make_pdf):
    assert pdf_page_count(make_pdf(["a", "b", "c"], "x.pdf")) == 3


def test_page_count_errors(tmp_path, encrypted_pdf):
    with pytest.raises(ConvertError, match="암호가 걸린 PDF입니다"):
        pdf_page_count(encrypted_pdf)
    bad = tmp_path / "가짜.pdf"
    bad.write_bytes(b"hello")
    with pytest.raises(ConvertError) as info:
        pdf_page_count(bad)
    assert str(info.value) == "PDF 파일을 열 수 없습니다 (손상된 파일일 수 있음)"


def test_page_count_no_pages(tmp_path):
    # pymupdf는 0쪽 문서를 저장하지 못하므로 직접 적는다
    empty = tmp_path / "빈.pdf"
    empty.write_bytes(
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )
    with pytest.raises(ConvertError) as info:
        pdf_page_count(empty)
    assert str(info.value) == "페이지가 없는 PDF입니다"


def test_convert_matches_v104(make_pdf):
    p = make_pdf(["첫째 쪽 글자", "둘째 쪽", "셋째 쪽"], "한글 이름.pdf")
    calls = []
    part = convert_pages(p, 1, 3, on_page=lambda: calls.append(1))
    with pymupdf.open(p) as d:
        expected = [pymupdf4llm.to_markdown(d, pages=[i], show_progress=False, use_ocr=False) for i in (1, 2)]
    assert part.texts == expected and part.fallback_pages == [] and len(calls) == 2


def test_cancel(make_pdf):
    with pytest.raises(Cancelled):
        convert_pages(make_pdf(["a"], "x.pdf"), 0, 1, is_cancelled=lambda: True)


def test_cancel_between_pages(make_pdf):
    done = []
    with pytest.raises(Cancelled):
        convert_pages(
            make_pdf(["a", "b", "c"], "x.pdf"),
            0,
            3,
            on_page=lambda: done.append(1),
            is_cancelled=lambda: len(done) >= 1,
        )
    assert len(done) == 1


def test_join_parts():
    assert join_parts([PdfPart(["a"], []), PdfPart(["b"], [3, 7])]) == "a\n\nb\n\n<!-- 일반 글자로만 변환된 쪽: 3, 7 -->\n"
    with pytest.raises(ConvertError) as info:
        join_parts([PdfPart([" ", ""], [])])
    assert str(info.value) == "추출된 텍스트가 없습니다 (스캔본·이미지 PDF일 수 있음)"


def test_join_parts_without_fallback():
    assert join_parts([PdfPart(["a", "b"], []), PdfPart(["c"], [])]) == "a\n\nb\n\nc"


def test_join_parts_caps_fallback_list():
    md = join_parts([PdfPart(["a"], list(range(1, 41))), PdfPart(["b"], list(range(41, 61)))])
    listed = ", ".join(str(n) for n in range(1, 51))
    assert md == f"a\n\nb\n\n<!-- 일반 글자로만 변환된 쪽: {listed} -->\n"


def test_fallback_page(make_pdf, monkeypatch):
    monkeypatch.setattr(pymupdf4llm, "to_markdown", lambda *a, **k: 1 / 0)
    done = []
    part = convert_pages(make_pdf(["글자"], "x.pdf"), 0, 1, on_page=lambda: done.append(1))
    assert part.fallback_pages == [1] and "글자" in part.texts[0]
    assert len(done) == 1


def test_fallback_without_plain_text(make_pdf, monkeypatch):
    monkeypatch.setattr(pymupdf4llm, "to_markdown", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(pymupdf.Page, "get_text", lambda *a, **k: 1 / 0)
    part = convert_pages(make_pdf(["a", "b"], "x.pdf"), 1, 2)
    assert part == PdfPart([""], [2])


def test_limit_ai_threads_idempotent():
    limit_ai_threads()
    first = onnxruntime.InferenceSession
    limit_ai_threads()
    assert onnxruntime.InferenceSession is first


@pytest.mark.parametrize("pass_options", [False, True])
def test_limit_ai_threads_options(pass_options):
    limit_ai_threads()
    model = next((Path(pymupdf.__file__).parent / "layout").rglob("*.onnx"))
    given = onnxruntime.SessionOptions() if pass_options else None
    session = onnxruntime.InferenceSession(str(model), sess_options=given, providers=["CPUExecutionProvider"])
    options = session.get_session_options()
    assert options.intra_op_num_threads == (2 if (os.cpu_count() or 2) >= 8 else 1)
    assert options.inter_op_num_threads == 1
    assert options.get_session_config_entry("session.intra_op.allow_spinning") == "0"
    if given is not None:
        assert given.inter_op_num_threads == 1  # 받은 옵션을 그대로 고쳐 쓴다
