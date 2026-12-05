"""HWPX → 마크다운. hwpx는 zip 안에 본문 XML이 들어 있는 형식이다."""

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET

from mdconv.errors import ConvertError

_SECTION_NAME = re.compile(r"Contents/section(\d+)\.xml", re.IGNORECASE)
_BLANKS = {"tab", "lineBreak", "fwSpace", "nbSpace"}
# 칸 위치·크기로 믿는 상한. 이보다 칸이 많은 표는 칸 수까지 믿는다. 넘는 값은 손상된 것으로 본다.
_MIN_GRID_LIMIT = 256


def hwpx_to_md(path: Path) -> str:
    """HWPX 파일의 본문을 마크다운 글로 바꾼다."""
    if not zipfile.is_zipfile(path):
        raise ConvertError("hwpx 형식이 아닙니다 (옛 .hwp 파일이거나 손상된 파일)")
    blocks: list[str] = []
    with zipfile.ZipFile(path) as zf:
        sections = sorted(
            (int(m.group(1)), name)
            for name in zf.namelist()
            if (m := _SECTION_NAME.fullmatch(name))
        )
        if not sections:
            raise ConvertError("본문을 찾을 수 없습니다 (배포용·암호 문서일 수 있음)")
        for _number, name in sections:
            for p in _children(ET.fromstring(zf.read(name)), "p"):
                blocks.extend(_para_blocks(p))
    if not blocks:
        raise ConvertError("추출된 텍스트가 없습니다")
    return "\n\n".join(blocks) + "\n"


# 태그 이름은 네임스페이스를 떼고 비교한다.
def _name(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _children(el: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in el if _name(child) == name]


def _para_blocks(p: ET.Element) -> list[str]:
    """문단 하나가 만드는 블록: 문단 글자, 이어서 문단에 든 표와 글상자를 문서 순서대로."""
    blocks = [_para_text(p)]
    for run in _children(p, "run"):
        for child in run:
            if _name(child) == "tbl":
                blocks.append(_table_md(child))
                continue
            for box in _text_boxes(child):
                for sub_list in _children(box, "subList"):
                    for inner in _children(sub_list, "p"):
                        blocks.extend(_para_blocks(inner))
    return [block for block in blocks if block]


def _para_text(p: ET.Element) -> str:
    """문단 자체의 글자. 표와 글상자 안의 글자는 들어가지 않는다."""
    parts: list[str] = []
    for run in _children(p, "run"):
        for child in run:
            name = _name(child)
            if name == "t":
                parts.append(_t_text(child))
            elif name in _BLANKS:
                parts.append(" ")
    return "".join(parts).strip()


def _t_text(t: ET.Element) -> str:
    parts = [t.text or ""]
    for child in t:
        parts.append(" " if _name(child) in _BLANKS else child.text or "")
        parts.append(child.tail or "")
    return "".join(parts)


def _text_boxes(el: ET.Element) -> Iterator[ET.Element]:
    """el 아래의 가장 바깥 글상자들. 묶음 개체(container) 안도 찾는다.

    글상자 안의 글상자는 그 문단을 처리할 때 읽으므로 여기서는 더 내려가지 않는다.
    """
    if _name(el) == "drawText":
        yield el
        return
    for child in el:
        yield from _text_boxes(child)


def _table_md(tbl: ET.Element) -> str:
    rows = [_children(tr, "tc") for tr in _children(tbl, "tr")]
    cells = [tc for row in rows for tc in row]
    if not cells:
        return ""
    # 칸이 1개뿐인 표(글 상자처럼 쓴 표)는 그냥 글자로
    if len(cells) == 1:
        return _cell_text(cells[0]).replace("<br>", "\n")

    texts: dict[tuple[int, int], str] = {}  # 병합 범위의 왼쪽 위 칸 → 글자
    taken: set[tuple[int, int]] = set()  # 칸이 차지한 모든 자리
    # 표 크기는 rowCnt·colCnt를 믿지 않고 실제 칸이 차지한 자리로 정한다
    height = width = 0
    limit = max(len(cells), _MIN_GRID_LIMIT)
    for row_index, row in enumerate(rows):
        for tc in row:
            row_span = _cell_span(tc, "rowSpan", limit)
            col_span = _cell_span(tc, "colSpan", limit)
            r, c = _cell_address(tc, limit)
            if r is None:
                r = row_index
            if c is None:
                c = 0
                while (r, c) in taken:
                    c += 1
            texts[r, c] = _cell_text(tc).replace("|", "\\|")
            taken.update((r + i, c + j) for i in range(row_span) for j in range(col_span))
            height = max(height, r + row_span)
            width = max(width, c + col_span)

    lines = [
        "| " + " | ".join(texts.get((r, c), "") for c in range(width)) + " |"
        for r in range(height)
    ]
    lines.insert(1, "|" + "---|" * width)
    return "\n".join(lines)


def _cell_span(tc: ET.Element, attr: str, limit: int) -> int:
    """칸이 차지하는 줄·칸 수. 없거나 읽을 수 없으면 1."""
    try:
        return _cell_int(tc, "cellSpan", attr, 1, limit) or 1
    except ValueError:
        return 1


def _cell_address(tc: ET.Element, limit: int) -> tuple[int | None, int | None]:
    """칸의 (줄, 칸) 위치. 없는 값은 None, 하나라도 읽을 수 없으면 둘 다 None."""
    try:
        return (
            _cell_int(tc, "cellAddr", "rowAddr", 0, limit - 1),
            _cell_int(tc, "cellAddr", "colAddr", 0, limit - 1),
        )
    except ValueError:
        return None, None


def _cell_int(tc: ET.Element, tag: str, attr: str, low: int, high: int) -> int | None:
    """칸 속성의 정수값. 없으면 None, 숫자가 아니거나 low~high를 벗어나면 ValueError."""
    for el in _children(tc, tag):
        if (value := el.get(attr)) is not None:
            number = int(value)
            if not low <= number <= high:
                raise ValueError(f"{attr}={number}")
            return number
    return None


def _cell_text(tc: ET.Element) -> str:
    """칸 안의 모든 문단(칸 안의 표와 글상자 포함) 글자를 <br>로 잇는다."""
    texts = (_para_text(el) for el in tc.iter() if _name(el) == "p")
    return "<br>".join(text for text in texts if text)
