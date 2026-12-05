# 진행 상황: MD 변환 도우미 v1.1.0 새로 만들기

- 마지막 갱신: 2026-12-05
- 작업 브랜치: `refactor/rewrite` (main에는 아직 병합하지 않음)
- 상태: **Task 1~7 구현·검토 완료, 최종 검토의 지적 사항 수정 완료. main 병합·릴리즈 전** (사용자 확인 대기)

## 다른 컴퓨터에서 이어 가는 방법

> 이 문서를 쓴 시점에는 구현 커밋을 push하지 않았다(`origin/refactor/rewrite`는 계획 단계인 `a6ab73c`까지).
> 다른 컴퓨터로 옮기기 전에 **지금 컴퓨터에서 먼저 `refactor/rewrite`를 push**해야 아래 방법으로 이어 갈 수 있다.

```powershell
git -C C:\Dev pull
cd C:\Dev\md_converter
git fetch
git switch refactor/rewrite
git pull
pip install -r requirements-dev.txt
python -m pytest
.\build.bat
```

- `python -m pytest`는 120개가 모두 통과해야 한다.
- `build.bat`의 결과물은 `dist\md_converter.exe`이다. `dist`는 git에 올라가지 않는다.
- `.superpowers\`의 작업 기록·단계별 보고서와 임시 폴더의 점검 스크립트도 git에 올라가지 않아 다른 컴퓨터에는 없다.
- 먼저 읽을 문서:
  - `C:\Dev\CLAUDE.md`: 작업 지침
  - [설계 문서](superpowers/specs/2026-12-05-rewrite-design.md): 왜·무엇을·어떤 규칙으로
  - [구현 계획](superpowers/plans/2026-12-05-rewrite.md): 7단계 작업, 단계별 테스트
- 참고로 만족스러웠던 선례: `C:\Dev\cbe_pa_summary`의 v3.0.0 새로 만들기(같은 방식의 설계·계획·패키지 구조).

## 한 일

1. 기존 `md_converter.py`(v1.0.4, 단일 파일 약 900줄)를 분석하고 설계 문서와 구현 계획을 작성했다(`04a6053`).
2. 구현 계획의 Task 1~7을 구현하고 단계마다 검토했다.
   1. 프로젝트 골격과 새 버전 확인
   2. HWPX 읽기(세로 병합 칸 위치, 글상자)
   3. PDF 변환
   4. 파일 고르기·저장 경로·작업 나누기(쪽 묶음 크기 `ceil(쪽수 / 일꾼 수)`, 1~8쪽)
   5. 변환 엔진(작업 분배, 진행 이벤트, 취소)
   6. 화면과 진입점, exe 빌드·점검(`build.bat`은 바꿀 필요가 없었다)
   7. v1.0.4와 결과·속도 비교(`tools/compare_v104.py`), 버전 1.1.0과 문서(`version.json`, `README.md`, `docs/change.md`, `images/screenshot.png`)
3. 전체 검토(`6568f8f..c1cf7ed`) 뒤 지적 사항을 고쳤다.
   - HWPX 표의 `cellSpan`·`cellAddr`가 숫자가 아니면 파일 전체가 실패하던 것, `colCnt`가 실제보다 크게 선언되면 빈 칸이 수천 개 생기던 것을 고쳤다.
   - 이 문서를 다시 썼다.

## 확인한 것

- **PDF 결과**: 비교용 PDF 12개(합 13쪽)에서 v1.0.4와 같다. 두 버전의 변환 엔진이 저장한 파일을 바이트 단위로 비교했고, 3·8·13·26·64쪽 PDF의 저장 파일도 바이트까지 같다.
- **HWPX 결과**: 비교용 HWPX 12개와 `sample.hwpx` 중 `hwpx06_personnel.hwpx`와 `sample.hwpx`만 v1.0.4와 다르다. 차이는 세로 병합 아래 줄의 칸 위치와, `sample.hwpx`에 추가된 글상자 글자 46개이며 빠진 글자는 없다. 최종 수정 뒤에도 13개 파일의 HWPX 결과는 수정 전과 같다.
- **속도**(12코어, 일꾼 4, 엔진 실행 시간, v1.0.4 → v1.1.0): 26쪽 2.70~2.96초 → 2.57~2.64초, 8쪽 1.85~1.88초 → 1.49~1.56초, 64쪽 4.46~4.53초 → 4.34~4.47초(묶음이 같아 사실상 차이 없음). 일꾼이 4개일 때 묶음이 달라지는 것은 2~28쪽 PDF뿐이다.
- **exe**: Task 6에서 창 자동 조작 스크립트로 점검해 17개 항목을 모두 통과했다(파일 추가·삭제, HWPX·PDF 변환, 진행 창, 취소, 종료 후 남은 프로세스 없음). exe의 출력은 원본 코드 실행 결과와 바이트까지 같았고 PDF가 일반 글자로 대체된 쪽은 없었다.

## 확인하지 못한 것

- 탐색기에서 실제로 끌어다 놓기(OS 드래그 앤 드롭). 처리 함수와 등록 코드만 확인했다.
- 100%보다 큰 화면 배율에서의 화면.
- 실제의 복잡한 PDF. 비교용 PDF는 1~2쪽짜리 작은 합성 문서이다(쪽마다 변환을 부르는 방식은 v1.0.4와 같음).

## 정한 것

| 항목 | 결정 |
|---|---|
| 버전 | v1.1.0 |
| 구조 | `mdconv/` 패키지(`hwpx`, `pdf`, `files`, `jobs`, `engine`, `updater`, `ui`, `errors`) + 얇은 진입점 `md_converter.py` |
| 화면 | v1.0.4와 같음(ttk 유지, customtkinter로 바꾸지 않음). 창 제목에 버전 표시만 추가 |
| PDF 결과 | v1.0.4와 글자 하나 다르지 않게 유지 |
| HWPX 표 크기 | `rowCnt`·`colCnt`가 아니라 실제 칸이 차지한 자리로 정함. 256(칸이 더 많은 표는 칸 수)을 넘는 병합 크기·위치는 손상된 값으로 봄 |
| 저장 | 덮어쓰기 금지(`"x"` 모드), 실패 시 반쯤 쓴 파일 삭제 |
| 테스트 | pytest. HWPX는 테스트에서 만든 작은 파일 + cbe_pa_summary의 `sample.hwpx`, PDF는 테스트에서 pymupdf로 생성 |
| 비교용 자료 | `C:\Dev\pii_masker\tests\fixtures\corpus`(PDF 12개, HWPX 12개) |

## 앞으로 할 일

### 1. 릴리즈 (모든 단계는 사용자 확인 후)

main의 `version.json`이 1.1.0이 되는 순간 v1.0.4 사용자에게 업데이트 안내가 뜬다. 순서를 지킨다.

1. `refactor/rewrite`를 로컬 main에 병합한다(아직 push하지 않음).
2. 병합 커밋에서 `python -m pytest`를 돌리고 `build.bat`으로 exe를 **새로 빌드**한다.
3. `dist\md_converter.exe`의 이름을 `HWPX-PDF_to-MD_converter_v1.1.0.exe`로 바꿔 **초안(임시저장) 릴리즈**(`v1.1.0`, 대상 main)에 먼저 올린다.
4. main을 push한다.
5. 바로 릴리즈를 게시한다.

릴리즈 전에 사용자가 exe에 파일을 한 번 끌어다 놓아 보면 좋다.

### 2. 후속 과제 (급하지 않음, v1.1.0에는 넣지 않음)

- 일꾼 프로세스가 죽으면(`BrokenProcessPool`) 남은 파일이 모두 실패한다. 새 풀에서 다시 돌리는 처리가 필요하다.
- 손상된 HWPX의 `BadZipFile`·`ParseError`가 영어 문구로 표시된다.
- 새 버전 확인이 JSON의 `null` 값을 글자 `"None"`으로 받아들인다.
- HWPX에서 표 캡션은 빠지고, 머리말·꼬리말 컨트롤 안의 글상자 글자는 출력된다.
- `tests/test_ui.py`의 대기 반복문에 시간 제한이 없다.
- `tools/compare_v104.py`는 두 버전의 오류 문구가 같으면 "같음"으로 세고, 없는 입력 경로는 말없이 건너뛴다.
- 변환 엔진이 오류로 멈췄을 때 완료 창에 "변환 안 함" 개수도 보여 준다(화면 문구를 바꾸지 않는 이번 범위에서는 제외. v1.0.4도 같음).

### 3. (선택) 다른 프로젝트

바이브코딩 초기에 만든 다른 프로젝트(excel_merge, pdf_helper 등)도 프로젝트마다 같은 방식으로 계획을 세울지 사용자와 정한다.
