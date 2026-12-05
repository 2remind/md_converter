"""PDF → MD: 쪽수 확인, 쪽 묶음 변환, 결과 합치기, onnx 스레드 제한.

pymupdf4llm과 onnxruntime은 불러오는 데 오래 걸리고, pymupdf4llm은 스레드 제한을 건
다음에 불러와야 하므로 함수 안에서 import한다.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from mdconv.errors import Cancelled, ConvertError

MAX_LISTED_PAGES = 50  # 결과 끝의 주석에 적는 "일반 글자로만 변환된 쪽"의 최대 개수


@dataclass
class PdfPart:
    """쪽 묶음 하나의 변환 결과."""

    texts: list[str]  # 쪽마다 하나씩
    fallback_pages: list[int]  # 일반 글자로만 변환된 쪽 번호(1부터)


def limit_ai_threads() -> None:
    """배치 분석 AI(onnxruntime)가 CPU를 독차지하지 않게 스레드 수를 제한한다.

    기본 설정은 대기 중에도 CPU를 계속 돌려(spinning) 변환이 몇 배 느려진다.
    pymupdf4llm을 불러오기 전에 불러야 한다. 변환 결과는 달라지지 않는다.
    """
    import onnxruntime as ort

    base = ort.InferenceSession
    if getattr(base, "_limited", False):
        return
    threads = 2 if (os.cpu_count() or 2) >= 8 else 1

    class LimitedSession(base):
        _limited = True

        def __init__(self, path_or_bytes, sess_options=None, *args, **kwargs):
            options = sess_options or ort.SessionOptions()
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = 1
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            super().__init__(path_or_bytes, options, *args, **kwargs)

    ort.InferenceSession = LimitedSession


def pdf_page_count(path: Path) -> int:
    """PDF의 쪽수. 변환할 수 없는 파일이면 ConvertError."""
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise ConvertError("PDF 파일을 열 수 없습니다 (손상된 파일일 수 있음)") from e
    with doc:
        if doc.needs_pass:
            raise ConvertError("암호가 걸린 PDF입니다")
        if doc.page_count == 0:
            raise ConvertError("페이지가 없는 PDF입니다")
        return doc.page_count


def convert_pages(
    path: Path,
    first: int,
    last: int,
    on_page: Callable[[], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> PdfPart:
    """first 쪽부터 last 쪽 앞까지(0부터 셈) 변환한다.

    쪽을 시작하기 전에 is_cancelled()가 참이면 Cancelled, 쪽을 마칠 때마다 on_page()를 부른다.
    """
    limit_ai_threads()
    import pymupdf4llm

    part = PdfPart([], [])
    with pymupdf.open(path) as doc:
        for page in range(first, last):
            if is_cancelled is not None and is_cancelled():
                raise Cancelled()
            try:
                # use_ocr=False: 글자 인식은 지원하지 않으므로 쪽마다 OCR 프로그램을 찾는 시간을 없앤다
                text = pymupdf4llm.to_markdown(doc, pages=[page], show_progress=False, use_ocr=False)
            except Exception:
                part.fallback_pages.append(page + 1)
                text = _plain_text(doc, page)
            part.texts.append(text)
            if on_page is not None:
                on_page()
    return part


def _plain_text(doc: pymupdf.Document, page: int) -> str:
    """마크다운 변환에 실패한 쪽의 일반 글자. 이것도 안 되면 빈 글자."""
    try:
        return doc[page].get_text("text")
    except Exception:
        return ""


def join_parts(parts: list[PdfPart]) -> str:
    """쪽 순서대로 놓인 묶음들을 MD 하나로 합친다. 글자가 하나도 없으면 ConvertError."""
    md = "\n\n".join(text for part in parts for text in part.texts)
    if not md.strip():
        raise ConvertError("추출된 텍스트가 없습니다 (스캔본·이미지 PDF일 수 있음)")
    fallback = [page for part in parts for page in part.fallback_pages]
    if fallback:
        listed = ", ".join(map(str, fallback[:MAX_LISTED_PAGES]))
        md += f"\n\n<!-- 일반 글자로만 변환된 쪽: {listed} -->\n"
    return md
