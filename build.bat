@echo off
rem Build a single exe: dist\md_converter.exe
rem Without collecting pymupdf and pymupdf4llm, every PDF conversion fails.
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name md_converter ^
  --icon md_converter.ico --add-data "md_converter.ico;." --collect-all pymupdf --collect-all pymupdf4llm ^
  --collect-all tkinterdnd2 --exclude-module pytest --exclude-module lxml ^
  md_converter.py
