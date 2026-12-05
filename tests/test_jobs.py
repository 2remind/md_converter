"""mdconv.jobs: 작업 나누기, 일꾼 수."""

import subprocess
import sys
from pathlib import Path

import pytest
from helpers import P

from mdconv.errors import ConvertError
from mdconv.jobs import Job, chunk_ranges, max_workers, plan_jobs


def test_import_is_light():
    """모듈을 불러오는 것만으로는 pymupdf4llm·onnxruntime·tkinter가 따라오지 않아야 한다."""
    code = (
        "import sys, mdconv.jobs;"
        "print([m for m in ('pymupdf4llm', 'onnxruntime', 'tkinter') if m in sys.modules])"
    )
    root = Path(__file__).parent.parent
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


@pytest.mark.parametrize("pages,workers,expected", [
    (26, 4, [(0, 7), (7, 14), (14, 21), (21, 26)]),
    (3, 4, [(0, 1), (1, 2), (2, 3)]),
    (100, 4, [(i, min(i + 8, 100)) for i in range(0, 100, 8)]),
    (5, 1, [(0, 5)]),
])
def test_chunk_ranges(pages, workers, expected):
    assert chunk_ranges(pages, workers) == expected


@pytest.mark.parametrize("cpu,n", [(None, 1), (1, 1), (2, 1), (4, 3), (12, 4)])
def test_max_workers(cpu, n):
    assert max_workers(cpu) == n


def test_plan_jobs(make_pdf, make_hwpx, tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"x")
    files = [make_pdf(["a"] * 10, "a.pdf"), make_hwpx(P("x")), bad]
    plan = plan_jobs(files, workers=2)
    assert [(j.file_index, j.first, j.last) for j in plan.jobs] == [(0, 0, 5), (0, 5, 10), (1, None, None)]
    assert plan.page_counts == {0: 10} and list(plan.errors) == [2]
    assert [j.path for j in plan.jobs] == [files[0], files[0], files[1]]
    assert isinstance(plan.errors[2], ConvertError)


def test_plan_jobs_upper_case_pdf_and_missing_file(make_pdf, tmp_path):
    """확장자는 대소문자를 가리지 않고, 사라진 파일은 그 파일만 오류가 된다."""
    files = [tmp_path / "없음.pdf", make_pdf(["a"], "B.PDF")]
    plan = plan_jobs(files, workers=4)
    assert plan.jobs == [Job(1, files[1], 0, 1)]
    assert list(plan.errors) == [0]
