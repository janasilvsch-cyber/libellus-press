"""Page layout from the scan's own text layer: where the body ends and the footnotes begin.

Used by ocr.py when title.toml has `[ocr] layout = "text-layer"`.

Many library scans (Google, Internet Archive, Acrobat "Paper Capture") carry a
hidden OCR text layer with the position and size of every line. We do not use
that text as the copy-text, but its geometry tells us reliably where the page
is cut up:

    folio / running head      top lines            stripped later by clean.py
    body                      main text size
    footnotes                 smaller type at the foot of the page
    catchword                 a lone "[word" at bottom right   (clean.py strips it, logged)
    digitiser's watermark     "Digitized by Google"           never OCR'd: not part of the book

The text of the layer is also kept as a third reading (pass C) that
collate.py uses to break ties between passes A and B.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

import pymupdf

WATERMARK_RE = re.compile(r"(?i)digiti[sz]ed|goog|^g[o0]{1,2}gle")
CATCHWORD_RE = re.compile(r"^\[\S+$")
NOTE_START_RE = re.compile(r"^\s*(\*|•|†|‡|§|‖|¶|\+|\|\|)")


@dataclass
class Line:
    y0: float
    y1: float
    x0: float
    x1: float
    size: float
    text: str


@dataclass
class Layout:
    width: float
    height: float
    body: tuple[float, float]
    notes: tuple[float, float] | None
    bottom: float  # top of the watermark, or the page foot
    lines: list[Line] = field(default_factory=list)
    body_size: float = 0.0

    def text_of(self, y0: float, y1: float) -> str:
        """The text layer's own reading of a band of the page (pass C)."""
        rows: list[list[Line]] = []
        for ln in sorted((ln for ln in self.lines if y0 - 1 <= (ln.y0 + ln.y1) / 2 < y1), key=lambda l: (l.y0, l.x0)):
            mid = (ln.y0 + ln.y1) / 2
            if rows and abs(mid - (rows[-1][0].y0 + rows[-1][0].y1) / 2) < 0.45 * (ln.y1 - ln.y0):
                rows[-1].append(ln)
            else:
                rows.append([ln])
        return "\n".join(" ".join(l.text.strip() for l in sorted(r, key=lambda l: l.x0)) for r in rows) + "\n"


def page_lines(page: pymupdf.Page) -> list[Line]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            text = "".join(s["text"] for s in ln["spans"])
            # The size of a line is the size of most of its letters.
            sizes = []
            for s in spans:
                sizes += [s["size"]] * len(s["text"].strip())
            x0, y0, x1, y1 = ln["bbox"]
            out.append(Line(y0, y1, x0, x1, statistics.median(sizes), text))
    return out


def analyse(page: pymupdf.Page, note_ratio: float = 0.93) -> Layout:
    W, H = page.rect.width, page.rect.height
    lines = page_lines(page)
    # Watermark: digitiser's mark near the foot of the page.
    bottom = H
    for ln in lines:
        if ln.y0 > 0.85 * H and WATERMARK_RE.search(ln.text.replace(" ", "")):
            bottom = min(bottom, ln.y0 - 2)
    lines = [ln for ln in lines if ln.y1 <= bottom + 2]
    if not lines:
        return Layout(W, H, (0, bottom), None, bottom, [], 0.0)
    # Body size: the type of the first lines of real length on the page (a
    # page can be mostly footnote, so the commonest size won't do).
    long_lines = sorted((ln for ln in lines if len(ln.text.strip()) > 25), key=lambda l: l.y0) or lines
    top = sorted(ln.size for ln in long_lines[:3])
    body_size = top[len(top) // 2]
    thr = body_size * note_ratio
    ordered = sorted(lines, key=lambda l: l.y0)
    # Ignore the catchword at the foot ("[of the") and specks (lines with
    # hardly a letter) when looking for the notes.
    def ignorable(ln: Line) -> bool:
        t = ln.text.strip().lstrip("·•.,'‘ ")
        letters = sum(ch.isalpha() for ch in t)
        catch = t.startswith(("[", "{", "(")) and ln.x0 > 0.45 * W and len(t.split()) <= 3
        return letters < 3 or catch
    tail = [ln for ln in ordered if not ignorable(ln)]
    # Notes: the run of small-type lines at the foot of the page. A short
    # last line of a paragraph can read small, so a run must hold a line of
    # real length.
    k = len(tail)
    while k > 0 and tail[k - 1].size < thr:
        k -= 1
    run = tail[k:]
    notes = None
    # A small-type editor's remark in square brackets ("[The foregoing are
    # from Cyril.]") ends a section; it is body text, not a footnote. Notes
    # then start at the first line that carries a note mark, if any.
    if run and run[0].text.strip().startswith("["):
        marked = [j for j, l in enumerate(run) if NOTE_START_RE.match(l.text)]
        run = run[marked[0]:] if marked else []
    if run and k > 0 and (any(len(l.text.strip()) > 25 for l in run) or NOTE_START_RE.match(run[0].text)):
        # Lines sharing a baseline with the body's last line belong to the body.
        top = run[0].y0
        notes = (top - 1.5, bottom)
        body = (0.0, top - 1.5)
    else:
        body = (0.0, bottom)
    return Layout(W, H, body, notes, bottom, lines, body_size)
