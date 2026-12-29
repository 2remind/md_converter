# md_converter

**Generated:** 2026-12-06 · **Updated:** 2026-12-26

## Purpose
PDF와 HWPX 문서를 마크다운(`.md`)으로 바꾸는 Windows 프로그램(MD 변환 도우미)입니다.

## Key Files
| File | 설명 |
|---|---|
| `md_converter.py` | 얇은 진입점 |
| `build.bat` | PyInstaller 빌드. `pymupdf`·`pymupdf4llm`을 `--collect-all` 하지 않으면 PDF 변환이 모두 실패함 |
| `build_all.bat`, `tools/build_all.py` | 필요한 도구를 확인한 뒤 exe(이 앱은 MSIX 설정이 없어 MSIX는 만들지 않음)를 한 번에 만듦. 끝나면 `dist\`에는 exe만, `dist\msix\`에는 `.msix`만 남기고 나머지는 `build\leftover\`로 옮김. 인증서 등록·스토어 제출은 하지 않음 |
| `tools/build_all.py`의 원본 | `dev` 저장소의 `# build`. 여기의 복사본은 직접 고치지 않음 |
| `pyproject.toml` | pytest 설정 |
| `requirements.txt / requirements-dev.txt` | 실행 / 개발 의존성 |

## Subdirectories
| Directory | 설명 |
|---|---|
| `mdconv/` | 프로그램 코드 (`mdconv/AGENTS.md`) |
| `tests/` | pytest 시험 (`tests/AGENTS.md`) |
| `tools/` | 버전 간 결과 비교 도구 (`tools/AGENTS.md`) |
| `docs/` | `change.md` 버전 이력, `progress.md` 진행 상황·남은 과제, `specs/` 설계서 |
| `images/` | README 화면 사진 |

## For AI Agents

### Working In This Directory
- 작업 전에 `docs/progress.md`의 정한 것과 후속 과제를 읽습니다.
- 버전 문자열은 `mdconv/__init__.py`의 `__version__`에만 있습니다.
- 저장할 때 기존 파일을 덮어쓰지 않습니다.
- 라이선스는 AGPL-3.0입니다(PyMuPDF).

### Testing Requirements
- `pip install -r requirements-dev.txt` 후 `python -m pytest`

## Dependencies

### External
- pymupdf, pymupdf4llm, onnxruntime, tkinterdnd2

## Manual Notes

- 작업 지침은 프로젝트 지침과, 로컬 PC 작업은 상위 작업 폴더의 `CLAUDE.md`(공통 지침, 별도 저장소)를 따릅니다.
- GitHub 릴리즈는 소스를 푸시한 뒤 그 커밋에서 빌드한 exe를 초안 릴리즈에 올리고 게시합니다.
- 릴리즈 파일 이름은 버전 없이 `md_converter.exe`입니다.
- 업데이트를 확인하는 코드와 `version.json`을 넣지 않습니다.
