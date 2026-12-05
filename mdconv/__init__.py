"""MD 변환 도우미: PDF·HWPX 문서를 마크다운(.md)으로 바꾸는 프로그램."""

import os
import sys

__version__ = "1.1.0"
APP_NAME = "MD 변환 도우미"

# 창 모드 exe에는 출력 대상이 없어(None) 라이브러리가 뭔가 출력하면 오류가 난다. 일꾼 프로세스에서도
# 무거운 모듈보다 먼저 채워지도록, 어느 하위 모듈을 불러오든 먼저 실행되는 이곳에 둔다.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
