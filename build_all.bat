@echo off
rem Build the exe and the store MSIX in one go. Details: tools\build_all.py
chcp 65001 >nul
cd /d "%~dp0"
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Python 3.10 이상이 필요합니다. https://www.python.org/downloads/ 에서 설치하고 PATH에 추가해 주세요.
  pause
  exit /b 1
)
python tools\build_all.py
set RESULT=%errorlevel%
pause
exit /b %RESULT%
