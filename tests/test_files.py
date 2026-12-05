"""mdconv.files: 목록에 넣을 파일 고르기, 저장 경로, 파일 쓰기."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from mdconv.files import (
    SUPPORTED,
    AddResult,
    add_message,
    collect_files,
    unique_path,
    write_markdown,
)


def test_import_has_no_tkinter():
    """화면 없이 시험할 수 있어야 하므로 tkinter가 따라오지 않아야 한다."""
    code = "import sys, mdconv.files; print('tkinter' in sys.modules)"
    root = Path(__file__).parent.parent
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_supported():
    assert SUPPORTED == (".pdf", ".hwpx")


def test_collect(tmp_path):
    (tmp_path / "하위").mkdir()
    for n in ["b.PDF", "a.hwpx", "하위/c.pdf", "옛.hwp", "x.txt"]:
        (tmp_path / n).write_bytes(b"")
    r = collect_files([tmp_path, tmp_path / "a.hwpx"], existing=[])
    assert [p.name for p in r.added] == ["a.hwpx", "b.PDF", "c.pdf"]
    assert (r.duplicate, r.unsupported, r.old_hwp) == (1, 1, 1)
    assert collect_files([tmp_path / "A.HWPX"], existing=r.added).duplicate == 1


def test_collect_folder_in_name_order_ignoring_case(tmp_path):
    for folder in ["나", "가", "가/속"]:
        (tmp_path / folder).mkdir()
    for n in ["C.pdf", "b.pdf", "나/1.pdf", "가/2.pdf", "가/속/3.pdf"]:
        (tmp_path / n).write_bytes(b"")
    r = collect_files([tmp_path], existing=[])
    assert [p.name for p in r.added] == ["b.pdf", "C.pdf", "2.pdf", "3.pdf", "1.pdf"]


def test_collect_returns_absolute_paths_from_strings(tmp_path, monkeypatch):
    (tmp_path / "a.pdf").write_bytes(b"")
    monkeypatch.chdir(tmp_path)
    r = collect_files(["a.pdf", os.path.join(str(tmp_path), ".", "a.pdf")], existing=[])
    assert r.added == [tmp_path / "a.pdf"]
    assert r.duplicate == 1
    assert collect_files(["a.pdf"], existing=[Path("A.PDF")]).duplicate == 1


@pytest.mark.skipif(sys.platform != "win32", reason="정션은 Windows에만 있다")
def test_collect_same_folder_with_junction_twice(tmp_path):
    """링크를 따라가 경로를 바꾸지 않으므로, 정션이 든 폴더를 다시 넣어도 모두 중복이다."""
    target = tmp_path / "대상"
    folder = tmp_path / "폴더"
    target.mkdir()
    folder.mkdir()
    (target / "a.pdf").write_bytes(b"")
    (folder / "b.pdf").write_bytes(b"")
    link = folder / "링크"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=True)
    try:
        first = collect_files([folder], existing=[])
        assert first.added == [folder / "b.pdf", link / "a.pdf"]  # 넣은 폴더 아래의 경로 그대로
        again = collect_files([folder], existing=first.added)
        assert again.added == []
        assert again.duplicate == 2
    finally:
        os.rmdir(link)  # 정션만 지워진다(대상 폴더의 내용은 남는다)
    assert (target / "a.pdf").exists()


def test_add_message():
    assert add_message(AddResult([Path("a")], 1, 2, 3)) == (
        "1개 추가 / 이미 있는 파일 1개 제외 / PDF·HWPX가 아닌 파일 2개 제외"
        " / 옛 .hwp 파일 3개 제외 (한글에서 hwpx로 저장 후 사용)")
    assert add_message(AddResult([], 0, 0, 0)) == "0개 추가"


def test_unique_path_korean_and_existing(tmp_path):
    d = tmp_path / "새 폴더 (2)"
    d.mkdir()
    (d / "보고서.md").write_text("기존")
    used = set()
    assert unique_path(d, "보고서", used).name == "보고서 (1).md"
    assert unique_path(d, "보고서", used).name == "보고서 (2).md"
    assert unique_path(d, "다른", used).name == "다른.md"


def test_unique_path_used_names_ignore_case(tmp_path):
    used = set()
    first = unique_path(tmp_path, "Report", used)
    assert first == tmp_path / "Report.md"
    assert used == {str(first).lower()}
    assert unique_path(tmp_path, "report", used).name == "report (1).md"


def test_write_markdown_utf8(tmp_path):
    p = tmp_path / "a.md"
    write_markdown(p, "# 제목\n본문 ✔\n")
    assert p.read_text(encoding="utf-8") == "# 제목\n본문 ✔\n"


def test_write_markdown_never_overwrites(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("기존", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_markdown(p, "새것")
    assert p.read_text(encoding="utf-8") == "기존"


def test_write_markdown_removes_partial_file(tmp_path):
    p = tmp_path / "a.md"
    # 짝 없는 대리 문자는 utf-8로 쓸 수 없어 파일을 만든 뒤에 실패한다
    with pytest.raises(UnicodeEncodeError):
        write_markdown(p, "앞부분\udcff")
    assert not p.exists()
