"""v1.0.4와 지금 mdconv의 변환 결과를 파일마다 비교한다.

v1.0.4 코드 꺼내기:  git show main:md_converter.py > {임시 폴더}\\v104.py
실행:                python tools/compare_v104.py <v104.py 경로> <입력 폴더 또는 파일>...

PDF가 하나라도 다르면 종료 코드 1. HWPX는 일부러 고친 것(병합 칸 위치, 글상자)이 있어
다름을 알려 주기만 한다.
"""

import importlib.util
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mdconv  # noqa: E402, F401  pymupdf보다 먼저: 출력 대상이 없을 때를 막는다
from mdconv.files import collect_files  # noqa: E402
from mdconv.hwpx import hwpx_to_md  # noqa: E402
from mdconv.jobs import chunk_ranges, max_workers  # noqa: E402
from mdconv.pdf import convert_pages, join_parts, pdf_page_count  # noqa: E402


def _load(path: str):
    spec = importlib.util.spec_from_file_location("v104", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def convert_old(v104_path: str, path: Path) -> str:
    v104 = _load(v104_path)
    try:
        if path.suffix.lower() != ".pdf":
            return v104.hwpx_to_md(str(path))
        pages = v104.pdf_page_count(str(path))
        texts, fallback = [], []
        for first in range(0, pages, v104.CHUNK_PAGES):
            part_texts, part_fallback = v104.pdf_chunk_to_md(str(path), first, min(first + v104.CHUNK_PAGES, pages))
            texts += part_texts
            fallback += part_fallback
        return v104.join_pdf_parts(texts, fallback)
    except Exception as e:
        return f"(오류) {e}"


def convert_new(path: Path) -> str:
    try:
        if path.suffix.lower() != ".pdf":
            return hwpx_to_md(path)
        ranges = chunk_ranges(pdf_page_count(path), max_workers(os.cpu_count()))
        return join_parts([convert_pages(path, first, last) for first, last in ranges])
    except Exception as e:
        return f"(오류) {e}"


def first_difference(old: str, new: str) -> str:
    old_lines, new_lines = old.split("\n"), new.split("\n")
    for number, (a, b) in enumerate(zip(old_lines, new_lines), 1):
        if a != b:
            return f"{number}번째 줄\n    v1.0.4: {a[:120]!r}\n    지금  : {b[:120]!r}"
    return f"줄 수가 다름 (v1.0.4 {len(old_lines)}줄, 지금 {len(new_lines)}줄)"


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    v104_path, inputs = argv[0], argv[1:]
    files = collect_files(inputs, []).added
    pdf_differs = 0
    counts = {"같음": 0, "다름": 0}
    # 두 쪽의 라이브러리 설정이 섞이지 않게 v1.0.4와 지금 코드를 서로 다른 프로세스에서 돌린다
    with ProcessPoolExecutor(max_workers=1) as old_pool, ProcessPoolExecutor(max_workers=1) as new_pool:
        old_results = [old_pool.submit(convert_old, v104_path, path) for path in files]
        new_results = [new_pool.submit(convert_new, path) for path in files]
        for path, old_future, new_future in zip(files, old_results, new_results):
            old, new = old_future.result(), new_future.result()
            if old == new:
                counts["같음"] += 1
                note = f"  [{old.splitlines()[0]}]" if old.startswith("(오류)") else ""
                print(f"같음  {path.name}  ({len(new)}자){note}", flush=True)
                continue
            counts["다름"] += 1
            pdf_differs += path.suffix.lower() == ".pdf"
            print(f"다름  {path.name}  첫 차이: {first_difference(old, new)}", flush=True)
    print(f"\n파일 {len(files)}개: 같음 {counts['같음']}, 다름 {counts['다름']} (그중 PDF {pdf_differs})")
    return 1 if pdf_differs or not files else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
