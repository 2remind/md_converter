"""여러 테스트가 함께 쓰는 픽스처를 모아 두는 곳."""

import zipfile
from pathlib import Path

import pytest

HS = "http://www.hancom.co.kr/hwpml/2011/section"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


@pytest.fixture
def make_hwpx(tmp_path):
    """<hs:sec> 안에 넣을 XML 조각으로 section0.xml 하나짜리 hwpx를 만든다."""

    def make(xml: str, name: str = "문서.hwpx") -> Path:
        path = tmp_path / name
        section = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="{HS}" xmlns:hp="{HP}">{xml}</hs:sec>'
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("Contents/section0.xml", section)
        return path

    return make


@pytest.fixture
def sample_hwpx() -> Path:
    """비식별화한 인사발령 문서."""
    return Path(__file__).parent / "fixtures" / "sample.hwpx"
