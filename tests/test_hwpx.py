import zipfile

import pytest
from helpers import CELL, P, P_WITH, TBL

from mdconv.errors import ConvertError
from mdconv.hwpx import hwpx_to_md


def test_paragraph_whitespace(make_hwpx):
    p = make_hwpx('<hp:p><hp:run><hp:t>가<hp:tab/>나<hp:lineBreak/>다</hp:t></hp:run></hp:p>')
    assert hwpx_to_md(p) == "가 나 다\n"


def test_row_span_alignment(make_hwpx):
    # A(0,0, 세로 2칸) | B(0,1)
    #                  | C(1,1)
    p = make_hwpx(P_WITH(TBL(CELL(0, 0, "A", rs=2), CELL(0, 1, "B"), CELL(1, 1, "C"))))
    assert hwpx_to_md(p) == "| A | B |\n|---|---|\n|  | C |\n"


def test_col_span_and_pipe(make_hwpx):
    p = make_hwpx(P_WITH(TBL(CELL(0, 0, "a|b", cs=2), CELL(1, 0, "x"), CELL(1, 1, "y"))))
    assert hwpx_to_md(p) == "| a\\|b |  |\n|---|---|\n| x | y |\n"


def test_cells_without_address_fill_empty_slots(make_hwpx):
    # cellAddr가 없으면 위에서 내려온 병합 칸을 건너뛰고 빈 자리를 왼쪽부터 채운다
    def tc(text, rs=1):
        return f'<hp:tc><hp:subList>{P(text)}</hp:subList><hp:cellSpan colSpan="1" rowSpan="{rs}"/></hp:tc>'

    table = f"<hp:tbl><hp:tr>{tc('A', rs=2)}{tc('B')}</hp:tr><hp:tr>{tc('C')}</hp:tr></hp:tbl>"
    assert hwpx_to_md(make_hwpx(P_WITH(table))) == "| A | B |\n|---|---|\n|  | C |\n"


def _two_row_table(first_cell_extra: str, table_attrs: str = "") -> str:
    """첫 줄 첫 칸의 위치·크기 XML만 바꿔 넣는 2x2 표 (A B / C D)."""
    first = f"<hp:tc><hp:subList>{P('A')}</hp:subList>{first_cell_extra}</hp:tc>"
    rest = [CELL(0, 1, "B")[-1], CELL(1, 0, "C")[-1], CELL(1, 1, "D")[-1]]
    return f"<hp:tbl {table_attrs}><hp:tr>{first}{rest[0]}</hp:tr><hp:tr>{rest[1]}{rest[2]}</hp:tr></hp:tbl>"


PLAIN_2X2 = "| A | B |\n|---|---|\n| C | D |\n"
ADDR_00 = '<hp:cellAddr colAddr="0" rowAddr="0"/>'


@pytest.mark.parametrize("value", ["x", "", "1.5", "0", "-2", "100000"])
@pytest.mark.parametrize("attr", ["colSpan", "rowSpan"])
def test_unusable_span_counts_as_one(make_hwpx, attr, value):
    spans = {"colSpan": "1", "rowSpan": "1", attr: value}
    xml = ADDR_00 + '<hp:cellSpan colSpan="{colSpan}" rowSpan="{rowSpan}"/>'.format(**spans)
    assert hwpx_to_md(make_hwpx(P_WITH(_two_row_table(xml)))) == PLAIN_2X2


@pytest.mark.parametrize("value", ["x", "", "-1", "100000"])
@pytest.mark.parametrize("attr", ["colAddr", "rowAddr"])
def test_unusable_address_is_ignored(make_hwpx, attr, value):
    # 한쪽이라도 읽을 수 없으면 cellAddr가 없는 칸처럼 빈 자리를 채운다
    address = {"colAddr": "0", "rowAddr": "0", attr: value}
    xml = '<hp:cellAddr colAddr="{colAddr}" rowAddr="{rowAddr}"/>'.format(**address)
    assert hwpx_to_md(make_hwpx(P_WITH(_two_row_table(xml)))) == PLAIN_2X2


@pytest.mark.parametrize("count", ["x", "", "-1", "3000"])
def test_declared_table_size_is_ignored(make_hwpx, count):
    # 표 크기는 rowCnt·colCnt가 아니라 실제 칸이 차지한 자리로 정한다
    table = _two_row_table(ADDR_00, f'rowCnt="{count}" colCnt="{count}"')
    assert hwpx_to_md(make_hwpx(P_WITH(table))) == PLAIN_2X2


def test_wide_span_is_kept(make_hwpx):
    # 칸 수보다 훨씬 큰 병합이라도 그럴듯한 크기면 그대로 둔다
    p = make_hwpx(P_WITH(TBL(CELL(0, 0, "제목", cs=100), CELL(1, 0, "x"), CELL(1, 99, "y"))))
    assert hwpx_to_md(p).splitlines()[1] == "|" + "---|" * 100


def test_single_cell_table_is_text(make_hwpx):
    p = make_hwpx(P_WITH(TBL(CELL(0, 0, "줄1", extra_p="줄2"))))
    assert hwpx_to_md(p) == "줄1\n줄2\n"


def test_nested_table_joins_cell_text(make_hwpx):
    inner = P_WITH(TBL(CELL(0, 0, "속1"), CELL(0, 1, "속2")))
    outer = (
        "<hp:tbl><hp:tr>"
        f'<hp:tc><hp:subList>{P("겉")}{inner}</hp:subList></hp:tc>'
        f'<hp:tc><hp:subList>{P("옆")}</hp:subList></hp:tc>'
        "</hp:tr></hp:tbl>"
    )
    assert hwpx_to_md(make_hwpx(P_WITH(outer))) == "| 겉<br>속1<br>속2 | 옆 |\n|---|---|\n"


def test_objects_follow_paragraph_text_in_order(make_hwpx):
    # 묶음 개체(container) 안의 글상자도 읽고, 문단 글자 다음에 개체 순서대로 낸다
    box = f"<hp:container><hp:rect><hp:drawText><hp:subList>{P('상자1')}{P('상자2')}</hp:subList></hp:drawText></hp:rect></hp:container>"
    table = TBL(CELL(0, 0, "a"), CELL(0, 1, "b"))
    p = make_hwpx(P_WITH(f"{box}{table}<hp:t>본문</hp:t>"))
    assert hwpx_to_md(p) == "본문\n\n상자1\n\n상자2\n\n| a | b |\n|---|---|\n"


def test_textbox_inside_textbox_is_read_once(make_hwpx):
    inner = f"<hp:rect><hp:drawText><hp:subList>{P('속')}</hp:subList></hp:drawText></hp:rect>"
    outer = f"<hp:rect><hp:drawText><hp:subList>{P_WITH('<hp:t>겉</hp:t>' + inner)}</hp:subList></hp:drawText></hp:rect>"
    assert hwpx_to_md(make_hwpx(P_WITH(outer))) == "겉\n\n속\n"


def test_sections_in_number_order(tmp_path):
    path = tmp_path / "여러구역.hwpx"
    with zipfile.ZipFile(path, "w") as zf:
        for n in (10, 2, 0):
            zf.writestr(
                f"Contents/section{n}.xml",
                f'<sec xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">{P(f"구역{n}")}</sec>',
            )
    assert hwpx_to_md(path) == "구역0\n\n구역2\n\n구역10\n"


def test_sample_row_span_alignment(sample_hwpx):
    lines = hwpx_to_md(sample_hwpx).splitlines()
    i = next(n for n, l in enumerate(lines) if l.startswith("| 일련<br>번호"))
    assert lines[i + 2].split(" | ")[2:5] == ["직급", "직위", "부서"]


def test_sample_textbox_before_table(sample_hwpx):
    blocks = hwpx_to_md(sample_hwpx).split("\n\n")
    i = next(n for n, b in enumerate(blocks) if b.startswith("| 일련<br>번호"))
    assert blocks[i - 1] == "승진" and blocks[i - 2] == "□ 5급 이상"


@pytest.mark.parametrize(
    "content,word",
    [(b"not zip", "hwpx 형식이 아닙니다"), ("zip-no-section", "본문을 찾을 수 없습니다")],
)
def test_errors(tmp_path, content, word):
    path = tmp_path / "나쁜.hwpx"
    if content == "zip-no-section":
        zipfile.ZipFile(path, "w").close()
    else:
        path.write_bytes(content)
    with pytest.raises(ConvertError, match=word):
        hwpx_to_md(path)


def test_empty_document(make_hwpx):
    with pytest.raises(ConvertError, match="추출된 텍스트가 없습니다"):
        hwpx_to_md(make_hwpx("<hp:p><hp:run><hp:t> </hp:t></hp:run></hp:p>"))
