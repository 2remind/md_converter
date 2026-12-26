# md_converter

**Generated:** 2026-12-06 · **Updated:** 2026-12-26

## Purpose
PDF와 HWPX 문서를 마크다운(`.md`)으로 바꾸는 Windows 프로그램(MD 변환 도우미)입니다.

## Key Files
| File | 설명 |
|---|---|
| `md_converter.py` | 얇은 진입점 |
| `build.bat` | PyInstaller 빌드. `pymupdf`·`pymupdf4llm`을 `--collect-all` 하지 않으면 PDF 변환이 모두 실패함 |
| `version.json` | 새 버전 확인용 정보(기능 폐지 대상, Manual Notes 참고) |
| `pyproject.toml` | pytest 설정 |
| `requirements.txt / requirements-dev.txt` | 실행 / 개발 의존성 |

## Subdirectories
| Directory | 설명 |
|---|---|
| `mdconv/` | 프로그램 코드 (`mdconv/AGENTS.md`) |
| `tests/` | pytest 시험 (`tests/AGENTS.md`) |
| `tools/` | 버전 간 결과 비교 도구 (`tools/AGENTS.md`) |
| `docs/` | `change.md` 버전 이력, `progress.md` 진행 상황·남은 과제, `superpowers/` 설계·계획 |
| `images/` | README 화면 사진 |

## For AI Agents

### Working In This Directory
- 작업 전에 `docs/progress.md`의 정한 것과 후속 과제를 읽습니다.
- 버전 문자열은 `mdconv/__init__.py`의 `__version__`과 `version.json`에 있습니다.
- 저장할 때 기존 파일을 덮어쓰지 않습니다.
- 라이선스는 AGPL-3.0입니다(PyMuPDF).

### Testing Requirements
- `pip install -r requirements-dev.txt` 후 `python -m pytest`

## Dependencies

### External
- pymupdf, pymupdf4llm, onnxruntime, tkinterdnd2

## Manual Notes

이 제목 아래의 내용은 사람이 적은 것으로, 다시 생성할 때 보존합니다.

- 작업 지침은 상위 작업 폴더의 `CLAUDE.md`(별도 저장소)를 따릅니다.
- 버전을 올려 푸시하기 전에 `version.json`, `README.md`, `docs/change.md`, `images/screenshot.png`를 살펴보고 필요한 것은 함께 커밋합니다.
- GitHub 릴리즈는 초안 릴리즈에 새 파일을 먼저 올리고, 소스와 `version.json`을 푸시한 다음 바로 게시합니다.
- 릴리즈 파일 이름은 버전 없이 `md_converter.exe`입니다.
- 새 버전 확인 기능은 폐지 대상입니다. 이 프로그램을 다음에 고칠 때 없앱니다. 그때 `version.json`을 옛 버전 안내용으로 남길지 사용자에게 묻고, 이 문서와 `mdconv/AGENTS.md`의 관련 줄도 함께 고칩니다.
