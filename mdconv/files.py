"""목록에 넣을 파일 고르기, 저장 경로 정하기, MD 파일 쓰기."""

import contextlib
import os
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

SUPPORTED = (".pdf", ".hwpx")


@dataclass
class AddResult:
    """파일을 목록에 넣으려 한 결과."""

    added: list[Path]
    duplicate: int
    unsupported: int
    old_hwp: int


def collect_files(paths: Iterable[str | Path], existing: Iterable[Path]) -> AddResult:
    """paths(파일·폴더)에서 existing 목록에 새로 넣을 파일을 고른다. 폴더는 하위 폴더까지 본다."""
    result = AddResult([], 0, 0, 0)
    have = {_key(_absolute(p)) for p in existing}
    for given in paths:
        for path in _expand(_absolute(given)):
            ext = path.suffix.lower()
            if ext == ".hwp":
                result.old_hwp += 1
            elif ext not in SUPPORTED:
                result.unsupported += 1
            elif _key(path) in have:
                result.duplicate += 1
            else:
                have.add(_key(path))
                result.added.append(path)
    return result


def _absolute(path: str | Path) -> Path:
    """절대 경로로 바꾼다. 링크·정션을 따라가거나 네트워크 드라이브를 UNC 경로로 바꾸지 않는다."""
    return Path(os.path.abspath(path))


def _expand(path: Path) -> Iterator[Path]:
    """파일은 그대로, 폴더는 안의 파일을 이름순으로(그 폴더의 파일 다음에 하위 폴더)."""
    if not path.is_dir():
        yield path
        return
    for folder, subfolders, names in os.walk(path):
        subfolders.sort(key=str.lower)  # os.walk가 이 순서대로 내려간다
        for name in sorted(names, key=str.lower):
            yield Path(folder, name)


def _key(path: Path) -> str:
    """대소문자만 다른 경로를 같게 보기 위한 비교용 글자."""
    return str(path).lower()


def add_message(r: AddResult) -> str:
    """파일을 넣은 뒤 기록 창에 보일 문구."""
    message = f"{len(r.added)}개 추가"
    if r.duplicate:
        message += f" / 이미 있는 파일 {r.duplicate}개 제외"
    if r.unsupported:
        message += f" / PDF·HWPX가 아닌 파일 {r.unsupported}개 제외"
    if r.old_hwp:
        message += f" / 옛 .hwp 파일 {r.old_hwp}개 제외 (한글에서 hwpx로 저장 후 사용)"
    return message


def unique_path(folder: Path, stem: str, used: set[str]) -> Path:
    """folder에 새로 만들 `{stem}.md` 경로. 이미 있거나 used에 든 이름이면 번호를 붙인다.

    고른 경로는 used에 넣는다.
    """
    path = folder / f"{stem}.md"
    number = 1
    while path.exists() or _key(path) in used:
        path = folder / f"{stem} ({number}).md"
        number += 1
    used.add(_key(path))
    return path


def write_markdown(path: Path, text: str) -> None:
    """path를 새로 만들어 쓴다. 이미 있으면 FileExistsError, 쓰다가 실패하면 만든 파일을 지운다."""
    file = path.open("x", encoding="utf-8")  # 여기서 실패하면 남의 파일이므로 지우지 않는다
    try:
        with file:
            file.write(text)
    except BaseException:
        with contextlib.suppress(OSError):  # 삭제 실패가 원래 오류를 가리지 않게
            path.unlink()
        raise
