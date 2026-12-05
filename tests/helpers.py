"""테스트에서 HWPX 본문 XML 조각을 만드는 도우미."""

from xml.sax.saxutils import escape


def P(text: str) -> str:
    """글자 하나만 든 문단."""
    return P_WITH(f"<hp:t>{escape(text)}</hp:t>")


def P_WITH(xml: str) -> str:
    """run 하나에 주어진 XML을 담은 문단."""
    return f"<hp:p><hp:run>{xml}</hp:run></hp:p>"


def CELL(row: int, col: int, text: str, rs: int = 1, cs: int = 1, extra_p: str | None = None):
    """표 칸 하나. TBL이 줄을 묶을 수 있게 (줄 번호, 칸 번호, 줄 수, 칸 수, XML)을 돌려준다."""
    paragraphs = P(text) + (P(extra_p) if extra_p is not None else "")
    xml = (
        f"<hp:tc><hp:subList>{paragraphs}</hp:subList>"
        f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/>'
        f'<hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/></hp:tc>'
    )
    return row, col, rs, cs, xml


def TBL(*cells) -> str:
    """CELL들을 rowAddr별 <hp:tr>로 묶은 표."""
    rows: dict[int, list[str]] = {}
    for row, _col, _rs, _cs, xml in cells:
        rows.setdefault(row, []).append(xml)
    row_count = max(row + rs for row, _col, rs, _cs, _xml in cells)
    col_count = max(col + cs for _row, col, _rs, cs, _xml in cells)
    body = "".join(f"<hp:tr>{''.join(rows[r])}</hp:tr>" for r in sorted(rows))
    return f'<hp:tbl rowCnt="{row_count}" colCnt="{col_count}">{body}</hp:tbl>'
