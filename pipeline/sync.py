"""Stage 6, Sync back: read Jack's annotations from a marked-up review PDF.

    python pipeline/sync.py titles/LIB-012-kybalion path/to/ch01-review.pdf [--dry-run]

Reads standard PDF comments (Acrobat, Preview, PDF Expert, etc.):
  * a comment on or beside a red disputed reading: "A", "B", or the reading
    itself (it may also name the dispute, e.g. "D0003 B")
  * strike-through (or highlight/underline) with a comment: replace the
    marked words with the comment text; strike-through with no comment
    deletes them
  * a comment alone of the form "old words -> new words"

Every applied change is written into master.md and logged in changes.log
with who = Jack. Anything the script can't place exactly (words not found,
or found more than once on that page) is left unapplied and listed in the
report, so nothing is guessed.

Writes <title>/review/chNN-sync-report.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title, read_disputes, write_disputes  # noqa: E402

MARKUP = {"StrikeOut", "Highlight", "Underline", "Squiggly", "Caret"}
NOTES = {"Text", "FreeText"}
ARROW = re.compile(r"^\s*(.+?)\s*(?:->|→|=>)\s*(.*?)\s*$", re.S)
DID = re.compile(r"\b(D\d{4,})\b")
NEAR = 45  # points: how close a comment must be to a dispute to count as answering it


def review_meta(doc: pymupdf.Document) -> dict | None:
    try:
        return json.loads(doc.embfile_get("libellus-review.json"))
    except Exception:
        return None


def source_page_of(page: pymupdf.Page, meta: dict | None, i: int) -> str | None:
    if meta and i < len(meta["pages"]):
        return str(meta["pages"][i]["source_page"])
    m = re.search(r"source p\. (\S+)", page.get_text())
    return m.group(1) if m else None


def marked_words(page: pymupdf.Page, annot: pymupdf.Annot) -> str:
    verts = annot.vertices or []
    quads = [pymupdf.Quad(verts[k:k + 4]).rect for k in range(0, len(verts) - 3, 4)] or [annot.rect]
    words = page.get_text("words")
    picked = []
    for w in words:
        r = pymupdf.Rect(w[:4])
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if any(q.contains(c) for q in quads):
            picked.append(w)
    picked.sort(key=lambda w: (w[5], w[6], w[7]))  # block, line, word order
    return " ".join(w[4] for w in picked)


def dispute_near(page: pymupdf.Page, annot: pymupdf.Annot, open_ids: list[str]) -> str | None:
    content = (annot.info.get("content") or "").strip()
    m = DID.search(content)
    if m and m.group(1) in open_ids:
        return m.group(1)
    best, best_d = None, NEAR
    for did in open_ids:
        for r in page.search_for(did):
            d = abs(annot.rect.y0 - r.y0) + max(0, max(r.x0 - annot.rect.x1, annot.rect.x0 - r.x1))
            if r.intersects(annot.rect + (-4, -4, 4, 4)):
                d = 0
            if d < best_d:
                best, best_d = did, d
    return best


def page_span(master: str, pnum: str) -> tuple[int, int] | None:
    m = re.search(rf"\[p\. {re.escape(pnum)}\]", master)
    if not m:
        return None
    nxt = re.search(r"\[p\. [^\]]+\]", master[m.end():])
    return m.end(), (m.end() + nxt.start()) if nxt else len(master)


def flexible(words: str) -> re.Pattern:
    """Match the marked words across any whitespace or line breaks in master.md."""
    parts = [re.escape(w) for w in words.split()]
    return re.compile(r"\s+".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("pdf")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    log = ChangeLog(t)
    if args.dry_run:
        log.add = lambda *a, **k: ""  # report only; write nothing
    master = t.master.read_text(encoding="utf-8")
    disputes = read_disputes(t)
    dmap = {d["id"]: d for d in disputes}
    doc = pymupdf.open(args.pdf)
    meta = review_meta(doc)

    applied, skipped, notes = [], [], []
    for i, page in enumerate(doc):
        pnum = source_page_of(page, meta, i)
        open_ids = [d for d in DID.findall(page.get_text()) if dmap.get(d, {}).get("status") == "open"]
        for annot in page.annots() or []:
            kind = annot.type[1]
            if kind not in MARKUP | NOTES:
                continue
            content = (annot.info.get("content") or "").strip()
            where = f"source p. {pnum}"

            # 1. Answers to disputed readings.
            did = dispute_near(page, annot, open_ids) if open_ids else None
            if did:
                d = dmap[did]
                ans = DID.sub("", content).strip().strip(":").strip()
                reading = {"A": d["A"], "B": d["B"]}.get(ans.upper(), ans)
                if not reading:
                    skipped.append(f"{where}: comment near {did} had no answer")
                    continue
                if f"[[{did}]]" not in master:
                    skipped.append(f"{where}: {did} not found in master.md")
                    continue
                master = master.replace(f"[[{did}]]", reading, 1)
                d.update(status="resolved", resolution=reading)
                log.add("sync", pnum, f"dispute:{ans.upper() if ans.upper() in ('A', 'B') else 'own'}",
                        f"{did} A={d['A']} | B={d['B']}", reading, who="Jack")
                applied.append(f"{where}: {did} → “{reading}”")
                open_ids.remove(did)
                continue

            # 2. Corrections.
            if kind in MARKUP:
                before = marked_words(page, annot)
                after = content
                if kind != "StrikeOut" and not content:
                    continue  # a plain highlight with no comment: nothing to apply
            else:
                m = ARROW.match(content)
                if not m:
                    if content:
                        notes.append(f"{where}: note “{content}”")
                    continue
                before, after = m.group(1), m.group(2)
            span = page_span(master, pnum) if pnum else None
            if not before or not span:
                skipped.append(f"{where}: couldn't place “{before or content}”")
                continue
            region = master[span[0]:span[1]]
            hits = list(flexible(before).finditer(region))
            if len(hits) != 1:
                skipped.append(f"{where}: “{before}” found {len(hits)} times on this page; not applied")
                continue
            h = hits[0]
            new_region = region[: h.start()] + after + region[h.end():]
            new_region = re.sub(r"  +", " ", new_region)
            master = master[: span[0]] + new_region + master[span[1]:]
            log.add("sync", pnum, "jack:correction", before, after, who="Jack")
            applied.append(f"{where}: “{before}” → “{after}”")

    report = [f"# Sync report: {Path(args.pdf).name}\n", f"\nApplied: {len(applied)} · Not applied: {len(skipped)} · Notes: {len(notes)}\n"]
    for head, items in (("Applied", applied), ("Not applied (needs a look)", skipped), ("Notes for Claude", notes)):
        if items:
            report.append(f"\n## {head}\n\n" + "\n".join(f"- {x}" for x in items) + "\n")
    text = "".join(report)
    if args.dry_run:
        print(text)
        return
    t.master.write_text(master, encoding="utf-8")
    write_disputes(t, disputes)
    order = (meta or {}).get("chapter", 0)
    out = t.dir / "review" / f"ch{order:02d}-sync-report.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
