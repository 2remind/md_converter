"""exe와 스토어 제출용 MSIX를 한 번에 만든다. 보통 저장소 최상위의 build_all.bat 으로 실행한다.

필요한 도구를 먼저 모두 확인해 없는 것을 알려 주고 멈춘다. 다 있으면 build.bat 을 실행하고,
msix 설정(tools/make_msix.py, msix/identity.json)이 있으면 MSIX까지 만든다.
아무것도 설치하지 않으며, 인증서 등록과 스토어 제출도 하지 않는다.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_BAT = ROOT / "build.bat"
MAKE_MSIX = ROOT / "tools" / "make_msix.py"
IDENTITY = ROOT / "msix" / "identity.json"
NOTICES = ROOT / "THIRD_PARTY_NOTICES.txt"


def installed(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def required_packages(uses_pyinstaller: bool, makes_msix: bool) -> list[str]:
    names = []
    if uses_pyinstaller:
        req = ROOT / "requirements.txt"
        lines = req.read_text(encoding="utf-8").splitlines() if req.exists() else []
        for line in lines:
            found = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line)
            if found and found.group(1).lower() != "pytest":
                names.append(found.group(1))
        names.append("pyinstaller")
    if makes_msix:
        names.append("pillow")
    unique = {n.lower(): n for n in names}
    return list(unique.values())


def has_makeappx() -> bool:
    if shutil.which("makeappx"):
        return True
    bases = (r"C:\Program Files (x86)\Windows Kits\10\bin", r"C:\Program Files\Windows Kits\10\bin")
    return any(any(Path(base).glob("*/x64/makeappx.exe")) for base in bases)


def missing_tools(uses_pyinstaller: bool, makes_msix: bool) -> list[str]:
    problems = []
    packages = [n for n in required_packages(uses_pyinstaller, makes_msix) if installed(n) is None]
    if packages:
        problems.append("파이썬 패키지가 없습니다. 다음 명령으로 설치해 주세요.\n"
                        f"      python -m pip install {' '.join(packages)}")
    if not uses_pyinstaller:
        csc = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        if not csc.exists():
            problems.append(".NET Framework 4.x 컴파일러(csc.exe)가 없습니다. .NET Framework 4.8을 설치해 주세요.")
    if makes_msix and not has_makeappx():
        problems.append("Windows SDK(MakeAppx)가 없습니다. 다음 주소에서 설치해 주세요.\n"
                        "      https://developer.microsoft.com/windows/downloads/windows-sdk/")
    return problems


def notice_mismatches() -> list[str]:
    """고지문에 적힌 버전과 지금 빌드에 쓰는 버전이 다른 항목."""
    if not NOTICES.exists():
        return []
    text = NOTICES.read_text(encoding="utf-8", errors="replace")
    result = []
    for name, version in re.findall(r"^={20,}\r?\n([A-Za-z][A-Za-z0-9._-]*) (\d[^\s]*)", text, re.M):
        now = platform.python_version() if name == "Python" else installed(name)
        if now and now != version:
            result.append(f"{name}: 고지문 {version}, 이 PC {now}")
    return result


def newest_exe(since: float) -> Path | None:
    built = [p for p in (ROOT / "dist").glob("*.exe") if p.stat().st_mtime >= since - 2]
    return max(built, key=lambda p: p.stat().st_mtime, default=None)


def main() -> int:
    uses_pyinstaller = "pyinstaller" in BUILD_BAT.read_text(encoding="utf-8", errors="replace").lower()
    makes_msix = MAKE_MSIX.exists() and IDENTITY.exists()

    problems = missing_tools(uses_pyinstaller, makes_msix)
    if problems:
        print("\n빌드를 시작하지 않았습니다. 아래를 먼저 준비해 주세요.")
        for number, problem in enumerate(problems, 1):
            print(f"  {number}. {problem}")
        return 1

    print("[1] exe 빌드")
    started = time.time()
    if subprocess.run(["cmd", "/c", "call", str(BUILD_BAT)], cwd=ROOT).returncode != 0:
        print("\nexe 빌드에 실패했습니다. 위의 오류를 확인해 주세요. 앱이 실행 중이면 닫고 다시 실행해 주세요.")
        return 1
    exe = newest_exe(started)
    if exe is None:
        print("\nbuild.bat 은 끝났지만 dist 폴더에 새 exe가 없습니다.")
        return 1

    msix = None
    if makes_msix:
        print("\n[2] MSIX 만들기")
        started = time.time()
        if subprocess.run([sys.executable, str(MAKE_MSIX)], cwd=ROOT).returncode != 0:
            print(f"\nMSIX를 만들지 못했습니다. exe는 만들어졌습니다: {exe}")
            return 1
        built = [p for p in (ROOT / "dist" / "msix").glob("*.msix") if p.stat().st_mtime >= started - 2]
        msix = max(built, key=lambda p: p.stat().st_mtime, default=None)

    print("\n완료")
    print(f"  exe : {exe}")
    if msix:
        print(f"  msix: {msix}")
    else:
        print("  msix: 만들지 않음 (tools\\make_msix.py 와 msix\\identity.json 이 없는 앱)")

    mismatches = notice_mismatches()
    if mismatches:
        print("\n주의: 오픈소스 고지문(THIRD_PARTY_NOTICES.txt)과 빌드에 쓴 버전이 다릅니다.")
        for item in mismatches:
            print(f"  - {item}")
        print("  배포하기 전에 python tools\\make_notices.py 로 고지문을 다시 만들어 커밋하고 다시 빌드해 주세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
