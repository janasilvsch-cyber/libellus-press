"""Stage 4, Publish for reading: one side-by-side review PDF per chapter.

    python pipeline/review.py titles/LIB-012-kybalion --chapter 1
    python pipeline/review.py titles/LIB-012-kybalion --all
    python pipeline/review.py titles/LIB-002-turba-philosophorum --all --split 20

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
With --split, a long chapter becomes chNN-partKK-review.pdf files, cut where a
level-2 heading starts a page; sync.py reads any of them, since it finds text
by source page.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tomllib
from pathlib import Path

import io

import pymupdf
from PIL import Image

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
h2 { font-size: 11pt; text-align: center; font-weight: normal; font-variant: small-caps; margin: 8pt 0 6pt 0; }
sup.fn { font-size: 7pt; color: #1f4e8c; }
hr { border: 0; border-top: 0.5pt solid #999; width: 30%; margin: 8pt 0 4pt 0; }
.fnp { font-size: 9pt; text-indent: 0; line-height: 1.3; }
.np { font-size: 7pt; color: #777; }
"""
NOTES_CSS = """
* { font-family: sans-serif; }
body { font-size: 7.5pt; line-height: 1.3; color: #333; }
p { margin: 0 0 5pt 0; }
.d { color: #9b2b1e; } .f { color: #7a6000; }
"""



def scan_jpeg(path: Path, height: int = 1600, quality: int = 72) -> bytes:
    """The page scan as a smaller JPEG, so review PDFs stay small enough to send.

    The OCR page images are 300 dpi PNGs (about 1.2 MB each); at 1600 px tall
    the print is still sharp on screen and the PDF is about a fifth the size.
    """
    im = Image.open(path)
    if im.height > height:
        im = im.resize((round(im.width * height / im.height), height), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("L").save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()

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


NOTE_START = "^["


def split_notes(p: str) -> tuple[str, list[str]]:
    """Take Pandoc inline notes ^[...] out of a paragraph: text with ⟦FNk⟧ markers, and the notes."""
    out, notes = [], []
    i = 0
    while i < len(p):
        if p.startswith(NOTE_START, i):
            depth, j = 1, i + 2
            while j < len(p) and depth:
                if p[j] == "\\":
                    j += 2
                    continue
                depth += {"[": 1, "]": -1}.get(p[j], 0)
                j += 1
            notes.append(p[i + 2: j - 1].replace("\\[", "[").replace("\\]", "]"))
            out.append(f"⟦FN{len(notes)}⟧")
            i = j
        else:
            out.append(p[i])
            i += 1
    return "".join(out), notes


def render_text(chunk: str, page: str, fixes: list[dict], disputes: dict, heading: str | None):
    notes: list[str] = []
    paras = [p.strip() for p in chunk.split("\n\n") if p.strip()]
    out = []
    footnotes: list[str] = []
    if heading:
        out.append(f"<h1>{html.escape(heading)}</h1>")

    def mark(h: str) -> str:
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

        return DISPUTE_RE.sub(disp, h)

    for p in paras:
        if p.startswith("# "):
            continue
        m = re.match(r"^(#{2,4}) (.*)$", p)
        if m:
            out.append(f"<h{len(m.group(1))}>{html.escape(m.group(2))}</h{len(m.group(1))}>")
            continue
        text, fns = split_notes(p)
        h = mark(html.escape(text))
        for k, fn in enumerate(fns, 1):
            n = len(footnotes) + 1
            h = h.replace(f"⟦FN{k}⟧", f"<sup class='fn'>{n}</sup>", 1)
            fh = mark(html.escape(fn))
            fh = re.sub(r"\[np\. ([^\]]+)\]", r"<span class='np'>[continues on p. \1]</span>", fh)
            footnotes.append(f"<p class='fnp'><sup>{n}</sup> {fh}</p>")
        out.append(f"<p>{h}</p>")
    if footnotes:
        out.append("<hr/>" + "".join(footnotes))
    return "".join(out), "".join(notes)


def split_parts(ch: dict, target: int) -> list[dict]:
    """Cut a long chapter into parts of about `target` source pages, each
    starting on the page where a level-2 heading (e.g. a Dictum) begins."""
    parts: list[dict] = []
    cur: list = []
    heads: list[str] = []
    for pnum, chunk in ch["pages"]:
        # heading text only: no footnote, nor the paragraph a page chunk may run on into
        h2 = [re.split(r"\^\[|\s{2,}|\n", h)[0].strip() for h in re.findall(r"(?m)^## (.*)$", chunk)]
        if h2 and len(cur) >= target:
            parts.append({"pages": cur, "heads": heads})
            cur, heads = [], []
        cur.append((pnum, chunk))
        heads += [h if len(h) <= 40 else h.split(",")[0] for h in h2]  # short form of a long title
    if cur:
        if parts and len(cur) < target // 3:  # a short tail joins the part before
            parts[-1]["pages"] += cur
            parts[-1]["heads"] += heads
        else:
            parts.append({"pages": cur, "heads": heads})
    return parts


def build_chapter(t, order: int, ch: dict, fixes_by_page: dict, disputes: dict, part: dict | None = None) -> Path:
    out_dir = t.dir / "review"
    out_dir.mkdir(exist_ok=True)
    doc = pymupdf.open()
    meta_pages = []
    label = ch["heading"]
    first_heading_page = ch["pages"][0][0] if ch["pages"] else None
    if part:
        heads = part["heads"]
        span = f"{heads[0]} to {heads[-1]}" if len(heads) > 1 else (heads[0] if heads else "")
        label = f"{ch['heading']} · part {part['n']} of {part['of']}" + (f" ({span})" if span else "")
        ch = {**ch, "pages": part["pages"]}
    for i, (pnum, chunk) in enumerate(ch["pages"]):
        page = doc.new_page(width=W, height=H)
        half = W / 2
        # Left: the scan.
        idx = t.scan_index(pnum)
        img = t.work / "pages" / f"p{idx:04d}.png" if idx else None
        left = pymupdf.Rect(GUTTER, 36, half - GUTTER / 2, H - GUTTER)
        if img and img.exists():
            page.insert_image(left, stream=scan_jpeg(img), keep_proportion=True)
        else:
            page.insert_textbox(left, f"(no scan image for source page {pnum})", fontsize=10)
        # Header: also the fallback for sync if the embedded data is lost.
        page.insert_text((GUTTER, 22), f"{t.code} · {label} · source p. {pnum} · review page {i + 1}/{len(ch['pages'])}",
                         fontsize=8, color=(0.35, 0.35, 0.35))
        page.draw_line((half, 30), (half, H - GUTTER), color=(0.8, 0.8, 0.8), width=0.5)
        # Right: our text, then the notes column.
        text_rect = pymupdf.Rect(half + GUTTER / 2, 36, W - 190, H - GUTTER)
        notes_rect = pymupdf.Rect(W - 180, 36, W - GUTTER, H - GUTTER)
        body, notes = render_text(chunk, pnum, fixes_by_page.get(pnum, []), disputes, ch["heading"] if pnum == first_heading_page and i == 0 else None)
        page.insert_htmlbox(text_rect, body, css=CSS, scale_low=0.4)
        if notes:
            page.insert_htmlbox(notes_rect, notes, css=NOTES_CSS, scale_low=0.4)
        meta_pages.append({"review_page": i + 1, "source_page": pnum, "text_rect": list(text_rect)})
    meta = {"code": t.code, "chapter": order, "heading": ch["heading"], "pages": meta_pages}
    if part:
        meta["part"] = part["n"]
    doc.embfile_add("libellus-review.json", json.dumps(meta).encode(), filename="libellus-review.json")
    doc.set_metadata({"title": f"{t.code} review · {label}", "creator": "libellus-press review.py"})
    out = out_dir / (f"ch{order:02d}-part{part['n']:02d}-review.pdf" if part else f"ch{order:02d}-review.pdf")
    doc.save(out, garbage=3, deflate=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--chapter", type=int, help="chapter order number (1 = first chapter)")
    g.add_argument("--all", action="store_true")
    ap.add_argument("--split", type=int, metavar="PAGES",
                    help="cut chapters longer than this into parts of about PAGES source pages, "
                         "each starting at a level-2 heading (chNN-partKK-review.pdf)")
    args = ap.parse_args()

    t = load_title(args.title)
    chapters = chapter_pages(t.master.read_text(encoding="utf-8"))
    disputes = {d["id"]: d for d in read_disputes(t)}
    fixes_by_page: dict[str, list] = {}
    for row in ChangeLog.read(t.changes):
        # Highlight every word-level change a machine or Claude made (not the
        # bulk house-style quote and dash changes), plus Jack's own.
        if (row["stage"] in ("collate", "witness", "restore", "ai") and row["after"]) or row["who"] == "Jack":
            fixes_by_page.setdefault(row["page"], []).append(row)
    todo = range(1, len(chapters) + 1) if args.all else [args.chapter]
    for k in todo:
        ch = chapters[k - 1]
        if args.split and len(ch["pages"]) > args.split * 1.5:
            parts = split_parts(ch, args.split)
            for n, part in enumerate(parts, 1):
                out = build_chapter(t, k, ch, fixes_by_page, disputes, {**part, "n": n, "of": len(parts)})
                print(f"review: {out}")
            continue
        out = build_chapter(t, k, ch, fixes_by_page, disputes)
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
