"""MD 변환 도우미 실행 파일. PDF·HWPX 문서를 마크다운(.md)으로 바꾼다.

exe 만들기: build.bat
"""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()  # exe(PyInstaller)에서 일꾼 프로세스가 화면을 다시 띄우지 않게
    from mdconv.ui import main

    main()
