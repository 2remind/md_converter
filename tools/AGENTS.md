# tools

**Parent context:** `../AGENTS.md`  
**Generated:** 2026-12-06 · **Updated:** 2026-12-06

## Purpose
개발용 보조 도구입니다.

## Key Files
| File | 설명 |
|---|---|
| `make_icon.py` | 아이콘 `md_converter.ico` 생성. 원본 그림은 `icon_large.svg`·`icon_small.svg`(Pillow, PyMuPDF 필요) |
| `compare_v104.py` | v1.0.4와 현재 `mdconv`의 변환 결과를 파일별로 비교 |

## For AI Agents

### Working In This Directory
- 두 버전의 오류 문구가 같으면 '같음'으로 세고, 없는 입력 경로는 말없이 건너뛰는 한계가 있습니다.

## Dependencies

### Internal
- `../mdconv/`
