"""%APPDATA%\\md_converter\\config.json 읽기·쓰기. 화면 밝기만 기억한다."""

import json
import os
from pathlib import Path

APPEARANCES = ("system", "light", "dark")


def settings_file() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / "md_converter" / "config.json"


def load_appearance(path: Path) -> str:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8")).get("appearance")
    except (OSError, ValueError, AttributeError):
        return "system"
    return value if value in APPEARANCES else "system"


def save_appearance(path: Path, appearance: str) -> None:
    """저장하지 못해도(권한 없음 등) 프로그램은 그대로 쓸 수 있어야 하므로 넘어간다."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"appearance": appearance}), encoding="utf-8")
    except OSError:
        pass
