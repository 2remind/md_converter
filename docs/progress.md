# 진행 상황: MD 변환 도우미 v1.1.0 새로 만들기

- 마지막 갱신: 2026-12-05
- 작업 브랜치: `refactor/rewrite` (main에는 아직 병합하지 않음)
- 상태: **계획 완료, 구현 시작 전** (사용자 검토와 실행 방식 결정 대기)

## 다른 컴퓨터에서 이어 가는 방법

```powershell
cd C:\Dev\md_converter
git fetch
git switch refactor/rewrite
git pull
pip install pymupdf4llm pymupdf onnxruntime tkinterdnd2 pytest pyinstaller
```

- `requirements-dev.txt`는 구현 Task 1에서 만든다. 그 전에는 위 명령으로 설치한다.
- 먼저 읽을 문서:
  - `C:\Dev\CLAUDE.md`: 작업 지침
  - [설계 문서](superpowers/specs/2026-12-05-rewrite-design.md): 왜·무엇을·어떤 규칙으로
  - [구현 계획](superpowers/plans/2026-12-05-rewrite.md): 7단계 작업, 단계별 테스트
- 참고로 만족스러웠던 선례: `C:\Dev\cbe_pa_summary`의 v3.0.0 새로 만들기(같은 방식의 설계·계획·패키지 구조).

## 이번 세션에서 한 일

1. `refactor/rewrite` 브랜치를 만들었다.
2. 기존 `md_converter.py`(v1.0.4, 단일 파일 약 900줄)를 분석했다.
3. 실제 파일로 확인한 것:
   - **HWPX 세로 병합 칸 버그**: `rowSpan`이 있는 표에서 다음 줄 칸이 왼쪽으로 밀린다. 인사발령 샘플 `sample.hwpx`의 두 번째 머리줄 `직급 | 직위 | 부서`가 0번 칸부터 찍힌다(원래 2번 칸).
   - **HWPX 글상자 누락**: `drawText`(글상자, `container` 묶음 안에 있음)의 글자를 읽지 않아 샘플의 표 제목 `승진` 등 46개가 빠진다.
   - **PDF 속도 측정**(12코어, 26쪽 PDF): 쪽마다 변환(현재 방식) 3.70초, 한 번에 변환(`page_chunks=True`) 4.30초이고 16쪽 결과가 달라짐 → 현재 쪽별 방식 유지. 일꾼 프로세스 시작 비용은 약 0.8초.
   - **작업 분배가 고르지 않음**: 무조건 8쪽 묶음이라 26쪽 한 개가 8·8·8·2쪽으로 나뉜다 → `ceil(쪽수 / 일꾼 수)`(1~8쪽)로 바꾸기로 함.
4. 설계 문서와 구현 계획을 작성해 커밋했다(`04a6053`).

## 정한 것

| 항목 | 결정 |
|---|---|
| 버전 | v1.1.0 |
| 구조 | `mdconv/` 패키지(`hwpx`, `pdf`, `files`, `jobs`, `engine`, `updater`, `ui`, `errors`) + 얇은 진입점 `md_converter.py` |
| 화면 | v1.0.4와 같음(ttk 유지, customtkinter로 바꾸지 않음). 창 제목에 버전 표시만 추가 |
| PDF 결과 | v1.0.4와 글자 하나 다르지 않게 유지 |
| 저장 | 덮어쓰기 금지(`"x"` 모드), 실패 시 반쯤 쓴 파일 삭제 |
| 테스트 | pytest. HWPX는 테스트에서 만든 작은 파일 + cbe_pa_summary의 `sample.hwpx`, PDF는 테스트에서 pymupdf로 생성 |
| 비교용 자료 | `C:\Dev\pii_masker\tests\fixtures\corpus`(PDF 10개, HWPX 12개) |

## 앞으로 할 일

1. 사용자에게 계획서 검토를 받고 실행 방식을 정한다.
   - 추천: 단계마다 새 에이전트가 구현하고 다른 에이전트가 검토하는 방식(`superpowers:subagent-driven-development`)
   - 다른 방법: 한 세션에서 모두 구현하고 마지막에 한 번 검토(`superpowers:executing-plans`)
2. 구현 계획의 Task 1~7을 차례로 진행한다.
   1. 프로젝트 골격과 새 버전 확인
   2. HWPX 읽기(병합 칸 위치, 글상자)
   3. PDF 변환
   4. 파일 고르기·저장 경로·작업 나누기
   5. 변환 엔진(작업 분배, 진행 이벤트, 취소)
   6. 화면과 진입점, exe 빌드·점검(exe에서 PDF 변환이 안 되면 `build.bat`에 `--collect-all pymupdf_layout` 추가)
   7. v1.0.4와 결과·속도 비교, 버전 1.1.0과 문서(`version.json`, `README.md`, `docs/change.md`, `images/screenshot.png`)
3. 구현이 끝나도 **main 병합·릴리즈는 사용자 확인 후**에 한다. main의 `version.json`이 바뀌면 기존 사용자에게 업데이트 안내가 뜬다.
4. (선택) 바이브코딩 초기에 만든 다른 프로젝트(excel_merge, pdf_helper 등)도 프로젝트마다 같은 방식으로 계획을 세울지 사용자와 정한다.
