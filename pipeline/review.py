"""Stage 4, Publish for reading: one side-by-side review PDF per chapter.

    python pipeline/review.py titles/LIB-012-kybalion --chapter 1
    python pipeline/review.py titles/LIB-012-kybalion --all

Each spread is one page of the copy-text: the scan on the left, our text of
the same page on the right.

  * yellow: a correction the pipeline made against pass A of the OCR, with
    the original reading in the notes column
  * red:    a disputed reading. Reading A is shown; A, B and the AI proposal
    are in the notes column

How Jack marks it up, in Adobe Acrobat or any app with standard comments:
  * a dispute: put a comment on it saying A, B, or the right reading
  * any other fix: strike the words through and type the new text in the
    comment (leave it empty to delete them), or add a comment like
    "old words -> new words"
Then save the PDF into the review folder and run sync.py.

Writes <title>/review/chNN-review.pdf (not committed; it is a build output).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tomllib
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
from common import DISPUTE_RE, PAGE_RE, ChangeLog, load_title, read_disputes  # noqa: E402

W, H = 1224, 792  # two letter pages side by side, landscape
GUTTER = 24
CSS = """
* { font-family: serif; }
body { font-size: 11pt; line-height: 1.38; }
p { margin: 0 0 6pt 0; text-indent: 14pt; }
h1 { font-size: 13pt; text-align: center; font-weight: normal; margin: 6pt 0 10pt 0; }
.fix { background-color: #fff2a8; }
.dis { background-color: #f6c9c4; }
.id { font-size: 6pt; color: #9b2b1e; }
.fid { font-size: 6pt; color: #8a6d00; }
"""
NOTES_CSS = """
* { font-family: sans-serif; }
body { font-size: 7.5pt; line-height: 1.3; color: #333; }
p { margin: 0 0 5pt 0; }
.d { color: #9b2b1e; } .f { color: #7a6000; }
"""


def chapter_pages(master: str) -> list[dict]:
    """Split master.md into chapters, and each chapter into source pages."""
    blocks = re.split(r"(?m)^(# .*)$", master)
    chapters = []
    for k in range(1, len(blocks), 2):
        heading, body = blocks[k], blocks[k + 1]
        pages: list[tuple[str, str]] = []
        parts = PAGE_RE.split(body)
        # parts = [before, n1, text1, n2, text2, ...]
        lead = parts[0].strip()
        for j in range(1, len(parts), 2):
            pages.append((parts[j], parts[j + 1]))
        if lead and pages:
            pages[0] = (pages[0][0], lead + " " + pages[0][1])
        chapters.append({"heading": heading[2:].strip(), "pages": pages})
    return chapters


def render_text(chunk: str, page: str, fixes: list[dict], disputes: dict, heading: str | None):
    notes: list[str] = []
    paras = [p.strip() for p in chunk.split("\n\n") if p.strip()]
    out = []
    if heading:
        out.append(f"<h1>{html.escape(heading)}</h1>")
    for p in paras:
        if p.startswith("# "):
            continue
        h = html.escape(p)
        for f in fixes:
            after = html.escape(f["after"])
            if after and after in h and f"data-c='{f['id']}'" not in h:
                h = h.replace(after, f"<span class='fix' data-c='{f['id']}'>{after}</span><span class='fid'>{f['id'][1:].lstrip('0')}</span>", 1)
                notes.append(f"<p class='f'><b>{f['id']}</b> {html.escape(f['rule'])}: OCR read “{html.escape(f['before'])}”</p>")

        def disp(m: re.Match) -> str:
            d = disputes.get(m.group(1), {})
            if d.get("status") == "resolved":
                return html.escape(d.get("resolution", ""))
            notes.append(
                f"<p class='d'><b>{m.group(1)}</b> A: “{html.escape(d.get('A', ''))}” · B: “{html.escape(d.get('B', ''))}”"
                + (f" · AI: “{html.escape(d['proposal'])}”" if d.get("proposal") else "") + "</p>"
            )
            return f"<span class='dis'>{html.escape(d.get('A', '?'))}</span><span class='id'>{m.group(1)}</span>"

        h = DISPUTE_RE.sub(disp, h)
        out.append(f"<p>{h}</p>")
    return "".join(out), "".join(notes)


def build_chapter(t, order: int, ch: dict, fixes_by_page: dict, disputes: dict) -> Path:
    out_dir = t.dir / "review"
    out_dir.mkdir(exist_ok=True)
    doc = pymupdf.open()
    meta_pages = []
    off = t.cfg.get("source", {}).get("page_offset", 0)
    for i, (pnum, chunk) in enumerate(ch["pages"]):
        page = doc.new_page(width=W, height=H)
        half = W / 2
        # Left: the scan.
        try:
            idx = int(pnum) + off
            img = t.work / "pages" / f"p{idx:04d}.png"
        except ValueError:
            img = None
        left = pymupdf.Rect(GUTTER, 36, half - GUTTER / 2, H - GUTTER)
        if img and img.exists():
            page.insert_image(left, filename=str(img), keep_proportion=True)
        else:
            page.insert_textbox(left, f"(no scan image for source page {pnum})", fontsize=10)
        # Header: also the fallback for sync if the embedded data is lost.
        page.insert_text((GUTTER, 22), f"{t.code} · {ch['heading']} · source p. {pnum} · review page {i + 1}/{len(ch['pages'])}",
                         fontsize=8, color=(0.35, 0.35, 0.35))
        page.draw_line((half, 30), (half, H - GUTTER), color=(0.8, 0.8, 0.8), width=0.5)
        # Right: our text, then the notes column.
        text_rect = pymupdf.Rect(half + GUTTER / 2, 36, W - 190, H - GUTTER)
        notes_rect = pymupdf.Rect(W - 180, 36, W - GUTTER, H - GUTTER)
        body, notes = render_text(chunk, pnum, fixes_by_page.get(pnum, []), disputes, ch["heading"] if i == 0 else None)
        page.insert_htmlbox(text_rect, body, css=CSS, scale_low=0.4)
        if notes:
            page.insert_htmlbox(notes_rect, notes, css=NOTES_CSS, scale_low=0.4)
        meta_pages.append({"review_page": i + 1, "source_page": pnum, "text_rect": list(text_rect)})
    meta = {"code": t.code, "chapter": order, "heading": ch["heading"], "pages": meta_pages}
    doc.embfile_add("libellus-review.json", json.dumps(meta).encode(), filename="libellus-review.json")
    doc.set_metadata({"title": f"{t.code} review · {ch['heading']}", "creator": "libellus-press review.py"})
    out = out_dir / f"ch{order:02d}-review.pdf"
    doc.save(out, garbage=3, deflate=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--chapter", type=int, help="chapter order number (1 = first chapter)")
    g.add_argument("--all", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    chapters = chapter_pages(t.master.read_text(encoding="utf-8"))
    disputes = {d["id"]: d for d in read_disputes(t)}
    fixes_by_page: dict[str, list] = {}
    for row in ChangeLog.read(t.changes):
        # Highlight every word-level change a machine or Claude made (not the
        # bulk house-style quote and dash changes), plus Jack's own.
        if (row["stage"] in ("collate", "witness", "restore") and row["after"]) or row["who"] == "Jack":
            fixes_by_page.setdefault(row["page"], []).append(row)
    todo = range(1, len(chapters) + 1) if args.all else [args.chapter]
    for k in todo:
        out = build_chapter(t, k, chapters[k - 1], fixes_by_page, disputes)
        print(f"review: {out}")
    # Mark the chapters Ready to read in chapters.toml (Notion is updated by Claude).
    path = t.dir / "chapters.toml"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        with open(path, "rb") as f:
            chs = tomllib.load(f).get("chapter", [])
        for c in chs:
            if c["order"] in todo and c.get("status") in ("Processing", "Needs rework"):
                text = re.sub(rf'(order = {c["order"]}\n(?:.*\n)*?status = )"[^"]*"', r'\1"Ready to read"', text, count=1)
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
