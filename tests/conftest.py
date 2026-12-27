"""여러 테스트가 함께 쓰는 픽스처를 모아 두는 곳."""

import zipfile
from pathlib import Path

import pymupdf
import pytest
from tkinterdnd2 import TkinterDnD

from mdconv import theme

HS = "http://www.hancom.co.kr/hwpml/2011/section"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


@pytest.fixture(scope="session")
def tk_root():
    # Tk를 여러 번 새로 만들면 가끔 Tcl 초기화가 실패하므로(tcl_findLibrary) 하나만 만들어 같이 쓴다
    root = TkinterDnD.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path_factory, monkeypatch):
    """사용자의 %APPDATA%와 Windows 화면 설정이 시험에 끼어들지 않게 한다."""
    monkeypatch.setenv("APPDATA", str(tmp_path_factory.mktemp("appdata")))
    monkeypatch.setattr(theme, "system_dark", lambda: False)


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
def make_pdf(tmp_path):
    """쪽별 글자 목록으로 PDF를 만든다. "korea" 글꼴이라 한글도 들어간다."""

    def make(pages: list[str], name: str) -> Path:
        path = tmp_path / name
        with pymupdf.open() as doc:
            for text in pages:
                doc.new_page().insert_text((72, 72), text, fontname="korea")
            doc.save(path)
        return path

    return make


@pytest.fixture
def encrypted_pdf(tmp_path) -> Path:
    """열 때 암호를 묻는 PDF."""
    path = tmp_path / "암호.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "secret")
        doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="user", owner_pw="owner")
    return path


@pytest.fixture
def sample_hwpx() -> Path:
    """비식별화한 인사발령 문서."""
    return Path(__file__).parent / "fixtures" / "sample.hwpx"
