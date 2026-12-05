import json

import pytest

from mdconv.updater import UpdateInfo, check_update, is_safe_url, update_message


def j(**kw): return lambda: json.dumps(kw).encode("utf-8")


def test_newer_version():
    info = check_update("1.1.0", j(version="1.10.0", download_url="https://x", notes="- a\\n- b"))
    assert info == UpdateInfo("1.10.0", "https://x", "- a\\n- b")


@pytest.mark.parametrize("latest", ["1.1.0", "1.0.9", "v1.1", ""])
def test_not_newer(latest):
    assert check_update("1.1.0", j(version=latest, download_url="https://x")) is None


def test_bom_and_errors():
    assert check_update("1.0.0", lambda: b'\xef\xbb\xbf{"version":"2.0.0","download_url":"https://x"}').version == "2.0.0"
    def boom(): raise OSError
    assert check_update("1.0.0", boom) is None
    assert check_update("1.0.0", lambda: b"<html>") is None


def test_update_message():
    msg = update_message("1.1.0", UpdateInfo("1.2.0", "https://x", "- a\\n- b"))
    assert msg == ("새 버전이 있습니다.\n\n현재 버전: 1.1.0\n최신 버전: 1.2.0\n"
                   "\n[변경 내용]\n- a\n- b\n\n지금 다운로드 페이지를 여시겠습니까?")
    assert "[변경 내용]" not in update_message("1.1.0", UpdateInfo("1.2.0", "https://x", ""))


def test_safe_url():
    assert is_safe_url("HTTPS://github.com") and not is_safe_url("file:///c:/x") and not is_safe_url("")
