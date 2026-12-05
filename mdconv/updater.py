"""새 버전 확인. 인터넷은 여기서만 쓰고, 실패하면 조용히 넘어간다."""

import json
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

UPDATE_URL = "https://raw.githubusercontent.com/2remind/md_converter/main/version.json"
TIMEOUT_SEC = 5


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    download_url: str
    notes: str


def parse_version(s: str) -> tuple[int, ...]:
    """'v1.10.0' → (1, 10, 0). 숫자가 없는 자리는 0으로 본다."""
    pieces = s.strip().lstrip("vV").split(".")
    return tuple(int(re.sub(r"\D", "", piece) or 0) for piece in pieces)


def _is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    # 자릿수가 다르면 0을 채워 비교한다 ('1.1'과 '1.1.0'은 같은 버전)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def _fetch() -> bytes:
    request = urllib.request.Request(UPDATE_URL, headers={"User-Agent": "update-checker"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:
        return response.read()


def check_update(current: str, fetch: Callable[[], bytes] | None = None) -> UpdateInfo | None:
    """current보다 새 버전이 있으면 그 정보를, 없거나 확인에 실패하면 None."""
    try:
        data = json.loads((fetch or _fetch)().decode("utf-8-sig"))
        info = UpdateInfo(str(data["version"]), str(data["download_url"]),
                          str(data.get("notes", "")))
        return info if _is_newer(info.version, current) else None
    except Exception:
        # 네트워크 차단, 파일 없음, 형식 오류 등은 모두 '새 버전 없음'으로 본다
        return None


def update_message(current: str, info: UpdateInfo) -> str:
    """업데이트 안내 팝업에 보일 문구."""
    message = f"새 버전이 있습니다.\n\n현재 버전: {current}\n최신 버전: {info.version}\n"
    # version.json의 notes에는 줄바꿈이 글자 '\n'으로 적혀 있을 수 있다
    notes = info.notes.replace("\\n", "\n").strip()
    if notes:
        message += f"\n[변경 내용]\n{notes}\n"
    return message + "\n지금 다운로드 페이지를 여시겠습니까?"


def is_safe_url(url: str) -> bool:
    """https 주소만 연다."""
    return url.lower().startswith("https://")
