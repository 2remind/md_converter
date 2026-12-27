# mdconv

**Parent context:** `../AGENTS.md`  
**Generated:** 2026-12-06 · **Updated:** 2026-12-26

## Purpose
프로그램 본체입니다. `ui`가 `engine.ConversionRun`을 스레드에서 돌리고 이벤트를 큐로 받습니다.

## Key Files
| File | 설명 |
|---|---|
| `engine.py` | 프로세스 풀 변환과 진행 이벤트. 화면을 모름 |
| `jobs.py` | 파일을 일꾼 작업으로 나누고 일꾼 수 결정 |
| `pdf.py` | PDF 쪽수 확인, 쪽 묶음 변환, 합치기, onnx 스레드 제한 |
| `hwpx.py` | HWPX → 마크다운 |
| `files.py` | 입력 파일 고르기, 저장 경로, 쓰기 |
| `ui.py` | 화면(ttk) |
| `theme.py` | 색·모양값(ttk 스타일), 화면 밝기 전환과 그림 버튼(`ModeButton`), 제목줄 색. 색 값은 다른 프로그램의 `theme.py`와 같게 유지 |
| `settings.py` | `%APPDATA%\md_converter\config.json` 읽기·쓰기(`appearance` 하나) |
| `errors.py` | 공용 예외 |

## For AI Agents

### Working In This Directory
- PDF 변환 결과는 v1.0.4와 글자 하나 다르지 않게 유지하기로 정했습니다.
- HWPX 표 크기는 `rowCnt`·`colCnt`가 아니라 실제 칸이 차지한 자리로 정합니다.
- 화면은 ttk를 유지합니다(customtkinter로 바꾸지 않음).
- tk 위젯은 `theme.paint`로 색을 칠해야 어두운 화면에서 흰색으로 남지 않습니다.

## Dependencies

### Internal
- `ui` → `engine`, `files`, `theme`, `settings`; `theme` → `settings`; `engine` → `jobs`, `pdf`, `hwpx`, `files`

### External
- pymupdf, pymupdf4llm, onnxruntime, tkinterdnd2
