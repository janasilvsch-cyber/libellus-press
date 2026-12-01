"""Stage 1, Ingest: render the scan and OCR every page twice.

    python pipeline/ocr.py titles/LIB-T01-kybalion [--pages 1-40]

Pass A: Tesseract (LSTM) on the plain greyscale page.
Pass B: Tesseract on a binarised, slightly sharpened copy with a different
        page-segmentation mode. The two passes fail in different places, which
        is what the collation step needs.

The plan also calls for an AI vision pass on hard pages (Greek, Hebrew,
diagrams). That pass happens in a Claude session: Claude reads the page image
for each disputed reading and writes its proposal into disputes.md. It is not
run from here, so the pipeline never needs an API key.

Writes (all under the title's work/ folder, which is not committed):
    pages/p0001.png    300 dpi page image
    ocr/A/p0001.txt    pass A text
    ocr/B/p0001.txt    pass B text
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from common import load_title  # noqa: E402

DPI = 300


def parse_range(spec: str | None, n: int) -> list[int]:
    if not spec:
        return list(range(1, n + 1))
    pages: list[int] = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            pages += list(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return [p for p in pages if 1 <= p <= n]


def tesseract(img: Path, psm: int, lang: str) -> str:
    out = subprocess.run(
        ["tesseract", str(img), "-", "--psm", str(psm), "-l", lang],
        capture_output=True, text=True, check=True,
    )
    return out.stdout


def binarise(src: Path, dst: Path) -> None:
    im = Image.open(src).convert("L")
    im = ImageOps.autocontrast(im, cutoff=1).filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.SHARPEN)
    # Simple global threshold at the image mean: good enough for clean print.
    hist = im.histogram()
    total = sum(hist)
    mean = sum(i * h for i, h in enumerate(hist)) / max(total, 1)
    im.point(lambda v: 255 if v > mean * 0.85 else 0, mode="1").save(dst)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--pages", help="scan pages to process, e.g. 1-40 or 3,5,9")
    ap.add_argument("--scan", help="override the scan path in title.toml")
    args = ap.parse_args()

    t = load_title(args.title)
    scan = Path(args.scan or t.cfg["source"]["scan"]).expanduser()
    if not scan.is_absolute():
        scan = (t.dir / scan).resolve()
    lang = t.cfg.get("ocr", {}).get("lang", "eng")

    pages_dir = t.work / "pages"
    a_dir, b_dir = t.work / "ocr" / "A", t.work / "ocr" / "B"
    for d in (pages_dir, a_dir, b_dir):
        d.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(scan)
    todo = parse_range(args.pages, doc.page_count)
    for i in todo:
        name = f"p{i:04d}"
        png = pages_dir / f"{name}.png"
        if not png.exists():
            doc[i - 1].get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY).save(png)
        bw = t.work / "ocr" / f"{name}.bw.png"
        binarise(png, bw)
        (a_dir / f"{name}.txt").write_text(tesseract(png, 3, lang), encoding="utf-8")
        (b_dir / f"{name}.txt").write_text(tesseract(bw, 6, lang), encoding="utf-8")
        bw.unlink()
        print(f"ocr {name}", flush=True)
    print(f"done: {len(todo)} pages -> {t.work / 'ocr'}")


if __name__ == "__main__":
    main()
