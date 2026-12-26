"""아이콘 만들기: 제목 기호(#)를 적은 종이. md_converter.ico를 만든다.
원본은 같은 폴더의 icon_large.svg(32칸, 32px 이상)와 icon_small.svg(16칸, 24px 이하)이다.
사용: python tools/make_icon.py  (Pillow와 PyMuPDF 필요)"""
import os

import pymupdf
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def draw(size):
    """작은 크기는 큰 그림을 줄이지 않고 따로 그린 단순한 그림을 쓴다."""
    name = "icon_large.svg" if size >= 32 else "icon_small.svg"
    with pymupdf.open(os.path.join(HERE, name)) as doc:
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(size / page.rect.width, size / page.rect.height), alpha=True)
    return Image.frombytes("RGBa", (pix.width, pix.height), pix.samples).convert("RGBA")


def main():
    frames = [draw(size) for size in SIZES]
    frames[-1].save(os.path.join(ROOT, "md_converter.ico"), format="ICO", sizes=[(s, s) for s in SIZES], append_images=frames[:-1])


if __name__ == "__main__":
    main()
