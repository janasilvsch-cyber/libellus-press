"""Make a small synthetic 'old book' scan for testing the pipeline.

    python tests/make_fixture.py tests/fixture/scan.pdf

The text is our own, not from any book. The pages are laid out like a
period edition (running heads, folios, long s, line-end hyphens, a word
hyphenated across a page break, a paragraph that runs over a page), then
rasterised with noise and blur so the OCR passes make real mistakes.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter

FONTFILE = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
FONT = pymupdf.Font(fontfile=FONTFILE)


def put(p, xy, text, size):
    p.insert_text(xy, text, fontname="dvs", fontfile=FONTFILE, fontsize=size)

PAGES = [
    # (running head, folio, lines). "" is a paragraph break.
    (None, None, ["", "", "", "THE LITTLE BOOK", "OF TESTING", "", "", "A FIXTURE FOR THE LIBELLUS PIPELINE", "", "", "", "", "", "LONDON, ONTARIO", "MMXXVI"]),
    ("THE LITTLE BOOK OF TESTING", "1", [
        "CHAPTER I.", "THE CRAFT OF THE PRINTER", "",
        "    It was the cuſtom of the old printers to set each",
        "line by hand, letter by letter, from a case of type",
        "that held a compartment for every sort. The work",
        "was slow, but it was exact, and a careful com-",
        "positor could set a page that would stand for a",
        "century without complaint from any reader.",
        "",
        "    The reader of such a page meets the long s, the",
        "ligature, and the word broken at the margin. None",
        "of these alter the sense of the text, and an editor",
        "may quietly mend them while keeping every word",
        "as the author left it. The principle is simple:",
        "what changes meaning is recorded, and what is mere",
        "accident of the press is set right without remark,",
        "though even then a careful editor keeps a note of",
        "each repair, so that another may follow the trail",
        "back to the page itself and judge it for him-",
    ]),
    ("THE LITTLE BOOK OF TESTING", "2", [
        "self. In this way the printed text and its source",
        "remain in conversation, and a scholar may cite",
        "either one with confidence.",
        "",
        "    Old paper is seldom kind to the machine that",
        "reads it. Foxing, show-through and faded ink all",
        "lead the engine astray, so that a firm word may",
        "come out as nonsense, or worse, as another word",
        "entirely. That is why we read every page twice,",
        "with two different methods, and look closely",
        "wherever the two readings part company. Where",
        "they agree we may proceed; where they disagree",
        "the eye of the editor must decide.",
    ]),
    ("THE LITTLE BOOK OF TESTING", "3", [
        "CHAPTER II.", "OF MARGINS AND MEASURES", "",
        "    A page is a field with borders, and the borders",
        "matter as much as the field. The inner margin",
        "must allow for the binding, the outer for the",
        "thumb, and the foot must be the deepest of all,",
        "for the eye rests there before it turns the leaf.",
        "",
        "    These proportions were known to the scribes",
        "long before the press, and the best printers kept",
        "them faithfully. A modern edition that ignores",
        "them may be accurate in every letter and yet feel",
        "wrong in the hand, which is a kind of error too.",
    ]),
]


def render(out: Path, seed: int = 7) -> None:
    random.seed(seed)
    vec = pymupdf.open()
    for head, folio, lines in PAGES:
        p = vec.new_page(width=360, height=560)
        y = 40
        if head:
            put(p, (180 - FONT.text_length(head, 7) / 2, y), head, 7)
            put(p, (320, y), folio, 8)
            y += 30
        for ln in lines:
            if ln.startswith("CHAPTER") or ln.isupper() and ln.strip():
                size = 10 if ln.startswith("CHAPTER") else 9
                put(p, (180 - FONT.text_length(ln, size) / 2, y), ln, size)
            elif ln:
                put(p, (30, y), ln, 9.5)
            y += 15
    # Rasterise and age the pages.
    out.parent.mkdir(parents=True, exist_ok=True)
    scan = pymupdf.open()
    for page in vec:
        pix = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        px = im.load()
        for _ in range(im.width * im.height // 900):  # specks
            x, y = random.randrange(im.width), random.randrange(im.height)
            px[x, y] = random.choice([40, 90, 140])
        im = im.rotate(0.35, fillcolor=245, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.9))
        im = im.point(lambda v: min(255, int(v * 0.93 + 14)))
        tmp = out.with_suffix(f".{page.number}.png")
        im.save(tmp)
        sp = scan.new_page(width=page.rect.width, height=page.rect.height)
        sp.insert_image(sp.rect, filename=str(tmp))
        tmp.unlink()
    scan.save(out, deflate=True)
    print(f"fixture scan: {out} ({scan.page_count} pages)")


if __name__ == "__main__":
    render(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixture/scan.pdf"))
