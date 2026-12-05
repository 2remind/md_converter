# tests

**Parent context:** `../AGENTS.md`  
**Generated:** 2026-12-06 · **Updated:** 2026-12-06

## Purpose
pytest 시험입니다.

## Key Files
| File | 설명 |
|---|---|
| `conftest.py` | 공용 픽스처 |
| `helpers.py` | HWPX 본문 XML 조각 생성 |
| `test_engine.py` | 실제 프로세스 풀 변환·취소 |
| `test_pdf.py, test_hwpx.py` | 형식별 변환 |
| `test_files.py, test_jobs.py` | 파일 처리와 작업 분배 |
| `test_ui.py, test_updater.py` | 화면과 버전 확인 |
| `fixtures/sample.hwpx` | 시험용 문서 |

## For AI Agents

### Testing Requirements
- 저장소 최상위에서 `python -m pytest`

## Dependencies

### Internal
- `../mdconv/`

## Manual Notes

이 제목 아래의 내용은 사람이 적은 것으로, 다시 생성할 때 보존합니다.
