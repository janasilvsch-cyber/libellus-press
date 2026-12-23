"""Stage 6, Sync back: read Jack's annotations from a marked-up review PDF.

    python pipeline/sync.py titles/LIB-012-kybalion path/to/ch01-review.pdf [--dry-run]

Reads standard PDF comments (Acrobat, Preview, PDF Expert, etc.):
  * a comment on or beside a red disputed reading: "A", "B", or the reading
    itself (it may also name the dispute, e.g. "D0003 B")
  * strike-through (or highlight/underline) with a comment: replace the
    marked words with the comment text; strike-through with no comment
    deletes them
  * a comment alone of the form "old words -> new words"
  * Acrobat's "Replace text" (a strike-through plus an insertion caret with
    the new words) and "Insert text" (a caret alone)

Each mark gets a number (M01, M02, ...) in the report. --hold M05,M07 leaves
those marks unapplied (listed as held) so they can be decided first.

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


def _chars(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, str, int]]:
    """Every character on the page with its box and line number, in reading order."""
    out, ln = [], 0
    for b in page.get_text("rawdict")["blocks"]:
        for line in b.get("lines", []):
            ln += 1
            for s in line["spans"]:
                for c in s["chars"]:
                    out.append((pymupdf.Rect(c["bbox"]), c["c"], ln))
    return out


def _quads(annot: pymupdf.Annot) -> list[pymupdf.Rect]:
    verts = annot.vertices or []
    return [pymupdf.Quad(verts[k:k + 4]).rect for k in range(0, len(verts) - 3, 4)] or [annot.rect]


def _join(chars) -> str:
    s, last = "", None
    for r, c, ln in chars:
        if last is not None and ln != last and not s.endswith(" "):
            s += " "
        s += c
        last = ln
    return re.sub(r"\s+", " ", s).strip()


def marked_text(page: pymupdf.Page, annot: pymupdf.Annot, ctx: int = 14):
    """(marked text, text just before it, text just after it), read character by character."""
    chars = _chars(page)
    qs = _quads(annot)
    def inside(r: pymupdf.Rect) -> bool:
        # A struck character: its centre is under the mark, or most of it is.
        if any(q.contains(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)) for q in qs):
            return True
        area = max(r.get_area(), 1e-6)
        return any((r & q).get_area() / area >= 0.4 for q in qs)

    idx = [k for k, (r, c, ln) in enumerate(chars) if not c.isspace() and inside(r)]
    if not idx:
        # Only a space is struck (e.g. "“ Fount" → "“Fount"): give the text on either side.
        l_, r_ = caret_context(page, annot, ctx)
        return "", l_, r_
    a, b = idx[0], idx[-1]
    return _join(chars[a:b + 1]), _join(chars[max(0, a - ctx):a]), _join(chars[b + 1:b + 1 + ctx])


def caret_context(page: pymupdf.Page, annot: pymupdf.Annot, ctx: int = 14):
    """Text on the caret's line just before and just after the caret point."""
    chars = _chars(page)
    r0 = annot.rect
    x = (r0.x0 + r0.x1) / 2
    # A caret sits on the baseline, under the line it belongs to; a strike-through
    # runs through the middle of its line.
    yc = r0.y0 if annot.type[1] == "Caret" else (r0.y0 + r0.y1) / 2
    best_line, best_d = None, 1e9
    for r, c, ln in chars:
        d = abs((r.y0 + r.y1) / 2 - yc) if not (r.y0 <= yc <= r.y1 + 4) else 0
        if d < best_d:
            best_line, best_d = ln, d
    k_split = None
    for k, (r, c, ln) in enumerate(chars):
        if ln == best_line and (r.x0 + r.x1) / 2 >= x:
            k_split = k
            break
    if k_split is None:
        k_split = max(k for k, (r, c, ln) in enumerate(chars) if ln == best_line) + 1
    return _join(chars[max(0, k_split - ctx):k_split]), _join(chars[k_split:k_split + ctx])


def flex(s: str) -> str:
    """Regex for text as rendered, matched against master.md: any whitespace run
    matches any whitespace, and a rendered dispute (reading + id) matches its marker."""
    out = []
    for tok in re.split(r"(\s+)", s):
        if not tok:
            continue
        if tok.isspace():
            out.append(r"\s*")
            continue
        pieces = re.split(r"(D\d{4,})", tok)
        for pc in pieces:
            if re.fullmatch(r"D\d{4,}", pc):
                out.append(r"\[\[" + pc + r"\]\]")
            elif pc:
                # master.md may carry Markdown italics (*The Kybalion*) that the
                # review PDF shows only as a font: let a * sit before or after any letter.
                out.append(r"\*?" + "".join(re.escape(c) + r"\*?" for c in pc))
    return "".join(out)


def strip_rendered_disputes(s: str, dmap: dict) -> str:
    """Rendered disputes show reading A then the id; drop the reading so the id stands for the marker."""
    def rep(m):
        did = m.group(2)
        a = dmap.get(did, {}).get("A", "")
        pre = m.group(1)
        if a and pre.endswith(a):
            pre = pre[: -len(a)]
        return pre + did
    return re.sub(r"(\S*?)(D\d{4,})", rep, s)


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
    ap.add_argument("--hold", help="comma-separated mark numbers (M05,M07) to leave unapplied")
    ap.add_argument("--only", help="apply just these marks (e.g. ones held earlier); hold the rest")
    ap.add_argument("--emend", action="store_true",
                    help="these marks change the copy-text's wording on purpose: log them as jack:emendation "
                         "so they are listed in the edition's table of emendations")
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

    held_ids = {x.strip().upper() for x in (args.hold or "").split(",") if x.strip()}
    only_ids = {x.strip().upper() for x in (args.only or "").split(",") if x.strip()}
    applied, skipped, notes, held = [], [], [], []
    mark_no = 0
    for i, page in enumerate(doc):
        pnum = source_page_of(page, meta, i)
        open_ids = [d for d in DID.findall(page.get_text()) if dmap.get(d, {}).get("status") == "open"]
        annots = [a for a in (page.annots() or []) if a.type[1] in MARKUP | NOTES]
        # Acrobat's "Replace text" is a strike-through plus a caret at its start
        # or end holding the new words. Pair them by position.
        strikes = [a for a in annots if a.type[1] == "StrikeOut"]
        pair: dict[int, pymupdf.Annot] = {}
        for c in (a for a in annots if a.type[1] == "Caret"):
            for s_ in strikes:
                cx, cy = (c.rect.x0 + c.rect.x1) / 2, (c.rect.y0 + c.rect.y1) / 2
                # Acrobat puts the caret at the start (or end) of the struck words.
                near = any(q.y0 - 2 <= cy <= q.y1 + 6 and min(abs(c.rect.x0 - q.x0), abs(cx - q.x1)) <= 8
                           for q in _quads(s_))
                if s_.xref not in pair and near:
                    pair[s_.xref] = c
                    break
        paired = {c.xref for c in pair.values()}
        for annot in annots:
            kind = annot.type[1]
            if kind == "Caret" and annot.xref in paired:
                continue
            content = (annot.info.get("content") or "").strip("\r\n")
            if kind in MARKUP and kind not in ("StrikeOut", "Caret"):
                cap = None
                if not content.strip():
                    continue  # a plain highlight with no comment: nothing to apply
            mark_no += 1
            mid = f"M{mark_no:02d}"
            where = f"{mid} · source p. {pnum}"
            left = right = ""
            ids: list[str] = []

            if kind in NOTES:
                did = dispute_near(page, annot, open_ids) if open_ids else None
                if did:
                    d = dmap[did]
                    ans = DID.sub("", content).strip().strip(":").strip()
                    reading = {"A": d["A"], "B": d["B"]}.get(ans.upper(), ans)
                    if not reading:
                        skipped.append(f"{where}: comment near {did} had no answer")
                        continue
                    if mid in held_ids:
                        held.append(f"{where}: {did} → “{reading}”")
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
                m = ARROW.match(content)
                if not m:
                    if content.strip():
                        notes.append(f"{where}: note “{content.strip()}”")
                    continue
                before, after = m.group(1), m.group(2)
            elif kind == "Caret":
                before, after = "", content
                left, right = caret_context(page, annot)
                if not after.strip():
                    continue
            else:
                before, left, right = marked_text(page, annot)
                cap = pair.get(annot.xref)
                after = (cap.info.get("content") or "").strip("\r\n") if cap else content.strip()

            before = strip_rendered_disputes(before, dmap)
            ids = DID.findall(before)
            if not before and not after.strip() and kind == "StrikeOut":
                label = f"close up the space between “{left}” and “{right}”"
            else:
                label = f"“{before}” → “{after}”" if before else f"insert “{after}” between “{left}” and “{right}”"
            if mid in held_ids or (only_ids and mid not in only_ids):
                held.append(f"{where}: {label}")
                continue
            span = page_span(master, pnum) if pnum else None
            if not span:
                skipped.append(f"{where}: couldn't find page {pnum} in master.md ({label})")
                continue
            region = master[span[0]:span[1]]
            # The review shows a small change number after each highlighted fix
            # ("nil8"); try with those numbers dropped if the text isn't found as is.
            def nofid(s: str) -> str:
                return re.sub(r"(?<=[^\d\s])\d{1,5}(?=\s|$|[^\w])", "", s)

            closing = not before and not after.strip() and kind == "StrikeOut"
            found = None
            n_hits = 0
            if closing:
                for l_, r_, cf in ((left, right, 0), (nofid(left), nofid(right), 0),
                                   (left, right, re.I), (nofid(left), nofid(right), re.I)):
                    hits = list(re.finditer(f"{flex(l_)}(\\s+){flex(r_)}", region, cf))
                    if len(hits) == 1:
                        found = (hits[0].start(1), hits[0].end(1))
                        break
            # Case-blind second try: a review PDF printed before pipeline/case.py
            # lower-cased the text still shows the old capitals.
            tries = [] if closing else [(b, l, r, f) for f in (0, re.I)
                                        for b, l, r in ((before, left, right), (nofid(before), nofid(left), nofid(right)))]
            for b_, l_, r_, flags in tries:
                pats = []
                if b_:
                    pats.append((f"({flex(b_)})", 1))
                pats.append((f"({flex(l_)})\\s*({flex(b_)})\\s*({flex(r_)})", 2))
                pats.append((f"({flex(l_)})\\s*({flex(b_)})", 2))
                pats.append((f"({flex(b_)})\\s*({flex(r_)})", 1))
                for pat, g in pats:
                    if not b_ and pat.startswith("()"):
                        continue
                    hits = list(re.finditer(pat, region, flags))
                    n_hits = len(hits)
                    if n_hits == 1:
                        found = (hits[0].start(g), hits[0].end(g))
                        break
                if found:
                    if flags:
                        label += " (matched ignoring capitals)"
                    break
            if not found:
                skipped.append(f"{where}: {label}: not found exactly once on this page; not applied")
                continue
            a0, a1 = found
            if closing and "\n" in region[a0:a1]:
                after = " "  # a struck paragraph break joins the paragraphs
            # A strike often catches the punctuation after the words. When the
            # replacement is words, keep that punctuation (and say so).
            kept = ""
            if before and after.strip() and after.strip() != '"':
                m_p = re.search(r"([,.;:!—]+)[’”‘“'\"?]*$", before)
                if m_p and not re.search(r"[,.;:!—]$", after.strip()):
                    kept = m_p.group(1)
                    after = after.rstrip() + kept
                    label += f" (kept the “{kept}” under the strike)"
            if after.strip() == '"':
                prev = region[a0 - 1:a0] if a0 else " "
                after = "“" if (prev.isspace() or prev in "(—[" or not prev) else "”"
            new_region = region[:a0] + after + region[a1:]
            new_region = re.sub(r"(?<=\S)  +(?=\S)", " ", new_region)
            master = master[: span[0]] + new_region + master[span[1]:]
            for did in ids:
                if did in dmap and dmap[did]["status"] == "open":
                    dmap[did].update(status="resolved", resolution=f"{after.strip()} (Jack, {mid})")
            rule = "jack:emendation" if args.emend else ("jack:insertion" if not before else "jack:correction")
            log.add("sync", pnum, rule, before or f"{left}|{right}",
                    after, who="Jack")
            applied.append(f"{where}: {label}")

    report = [f"# Sync report: {Path(args.pdf).name}\n", f"\nApplied: {len(applied)} · Not applied: {len(skipped)} · Held: {len(held)} · Notes: {len(notes)}\n"]
    for head, items in (("Applied", applied), ("Not applied (needs a look)", skipped), ("Held for a decision", held), ("Notes for Claude", notes)):
        if items:
            report.append(f"\n## {head}\n\n" + "\n".join(f"- {x}" for x in items) + "\n")
    text = "".join(report)
    if args.dry_run:
        print(text)
        return
    t.master.write_text(master, encoding="utf-8")
    write_disputes(t, disputes)
    order = (meta or {}).get("chapter", 0)
    part = (meta or {}).get("part")
    out = t.dir / "review" / (f"ch{order:02d}-part{part:02d}-sync-report.md" if part else f"ch{order:02d}-sync-report.md")
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
