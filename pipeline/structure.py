"""Stage 3b, Structure: assemble the cleaned pages into master.md.

    python pipeline/structure.py titles/LIB-012-kybalion [--force]

master.md is the one source of truth for the edition. Once it exists, all
further changes go through the logged steps (sync.py, or a logged edit), so
this script refuses to overwrite it without --force.

What it does:
  * puts a source-page marker [p. 47] where each page of the copy-text begins
  * carries a paragraph across a page break when it plainly continues
  * rejoins a word hyphenated across a page break (logged)
  * turns "CHAPTER I" + a short title line into "# I · Title"
  * writes chapters.toml: one entry per chapter with its source pages

Footnotes (pages cleaned with a @@NOTES@@ section, see ocr.py layout mode):
  * each note's mark in the text (* † ‡ §, often read as + or t) is replaced
    by the note itself as a Pandoc inline note ^[...], logged with rule
    structure:footnote. Notes stay on their page, so sync.py finds them.
  * a note continued on the next page is joined to its note, with an
    [np. N] marker where the scan's page N begins.
  * with [structure] note_marks_in_order = true (notes marked * † ‡ § ‖ ¶
    afresh on each page), a note's mark is known from its place on the page, so
    a mark OCR misread (a quote, a bullet, "t" stuck to the word) still finds it.
  * a note whose mark can't be found is listed in work/unplaced-notes.md
    and left out of master.md until it is placed by hand (logged).

Headings: title.toml can list them ([[structure.heading]]: page, match,
level, title, or sequence for a recurring heading such as "The Fifth Dictum",
whose titles are used in order) for books whose divisions are not "CHAPTER I", and
part_re turns e.g. "PART IV." into a level-2 heading "## Part IV".

Verse and tables are not handled yet.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from collate import load_words  # noqa: E402
from common import DISPUTE_RE, PAGE_RE, from_roman, ChangeLog, load_title, read_disputes, write_disputes  # noqa: E402

SMALL = set("a an and as at but by for in nor of on or the to with".split())


def roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, r in vals:
        while n >= v:
            out += r
            n -= v
    return out


def title_case(s: str) -> str:
    out = []
    for k, w in enumerate(s.split()):
        if DISPUTE_RE.fullmatch(w):
            out.append(w)
            continue
        w = w.lower()
        out.append(w if k and w in SMALL else w[:1].upper() + w[1:])
    return " ".join(out)


END_PUNCT = re.compile(r"[.!?:”\"’')\]]$")
NOTES_SEP = "@@NOTES@@"
NOTE_MARK = re.compile(r"^\s*(\*|†|‡|§|‖|¶|\+|\|\||[tf}{$](?=\s?[A-Z“‘\"(\[]))\s?")
# The same marks in the running text. * and † (read + or }) can sit anywhere
# after a word; t, f and ‡ misreadings only count right after punctuation.
REF_RE = {
    # (not the "* * * *" that marks an omission)
    "*": re.compile(r"(?<![*\s])\s?\*(?!\s?\*)(?<!\*\s\*)|(?<=[\s—])\*(?=\s|$)(?!\s\*)(?<!\*\s\*)"),
    "†": re.compile(r"(?<=[\w.,;:!?’”\")\]])\s?[+†}]|(?<=[.,;:!?’”\")\]])[tf]\b"),
    "‡": re.compile(r"(?<=[\w.,;:!?’”\")\]])\s?[‡}{$]|(?<=[.,;:!?’”\")\]])[tf]\b"),
    "§": re.compile(r"(?<=[\w.,;:!?’”\")\]])\s?§"),
    "‖": re.compile(r"(?<=[\w.,;:!?’”\")\]])\s?(?:‖|\|\|)"),
    "¶": re.compile(r"(?<=[\w.,;:!?’”\")\]])\s?¶"),
}
MARK_CLASS = {"*": "*", "†": "†", "+": "†", "‡": "‡", "§": "§", "‖": "‖", "||": "‖", "¶": "¶",
              "t": "†", "f": "†", "}": "†", "{": "‡", "$": "‡"}


ORDER = ["*", "†", "‡", "§", "‖", "¶"]
AMBIG_MARK = re.compile(r"^\s*([“”\"•~■^]|‘‘|''|’’)\s?")
# A note mark OCR has run into the word before it: "coppert", "water}".
LOOSE_REF = re.compile(r"(?<![\w’'])([A-Za-z]{2,})([tf}{$+|§*])(?=[\s.,;:!?)\]’”—]|$)")


def find_ref(page_paras: list[str], pos: tuple[int, int], cls: str, words: set[str] | None):
    """The next mark of class `cls` in the page's text after `pos`. With `words`,
    a mark misread as a letter stuck to its word ("coppert") counts too, when the
    word without it is a word and the word with it is not."""
    for pi in range(pos[0], len(page_paras)):
        start = pos[1] if pi == pos[0] else 0
        mm = REF_RE[cls].search(page_paras[pi], start)
        if words is not None:
            for lm in LOOSE_REF.finditer(page_paras[pi], start):
                if mm and lm.start(2) >= mm.start():
                    break
                stem, tail = lm.group(1), lm.group(2)
                if tail in "*§" and tail != cls:
                    continue  # a mark of another note, read right
                if stem.lower() in words and (stem + tail).lower() not in words:
                    return pi, _Span(lm.start(2), lm.end(2), tail)
        if mm:
            return pi, mm
    return None


class _Span:
    """A match-like object for a mark found by LOOSE_REF."""
    def __init__(self, a: int, b: int, text: str):
        self._a, self._b, self._t = a, b, text

    def start(self) -> int:
        return self._a

    def end(self) -> int:
        return self._b

    def group(self) -> str:
        return self._t


def note_inline(text: str) -> str:
    """A note as Pandoc inline-note text: unbalanced brackets escaped."""
    depth = 0
    out = []
    for ch in text:
        if ch == "[":
            depth += 1
        elif ch == "]":
            if depth == 0:
                out.append("\\]")
                continue
            depth -= 1
        out.append(ch)
    s = "".join(out)
    if depth:  # an opening bracket never closed: escape them all
        s = s.replace("\\]", "]").replace("[", "\\[").replace("]", "\\]")
        s = re.sub(r"\\\[\\\[(D\d{4,})\\\]\\\]", r"[[\1]]", s)
        s = re.sub(r"\\\[np\. ([^\\\]]+)\\\]", r"[np. \1]", s)
    return s



def heading_notes(s: str) -> tuple[str, str]:
    """Split the Pandoc inline notes ^[...] off the end of a heading line."""
    notes = ""
    while s.endswith("]"):
        depth, j = 0, len(s) - 1
        while j >= 0:
            if s[j] == "]" and (j == 0 or s[j - 1] != "\\"):
                depth += 1
            elif s[j] == "[" and (j == 0 or s[j - 1] != "\\"):
                depth -= 1
                if depth == 0:
                    break
            j -= 1
        if j > 0 and s[j - 1] == "^":
            notes = s[j - 1:] + notes
            s = s[: j - 1].rstrip()
        else:
            break
    return s, notes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--force", action="store_true", help="overwrite an existing master.md")
    args = ap.parse_args()

    t = load_title(args.title)
    if t.master.exists() and not args.force:
        sys.exit(f"{t.master} exists; it is the source of truth. Use --force only to rebuild a test title.")
    scfg = t.cfg.get("structure", {})
    chap_re = re.compile(scfg.get("chapter_re", r"^CHAPTER [IVXLC]+\.?$"))
    head_cfg = scfg.get("heading", [])
    part_re = re.compile(scfg["part_re"]) if scfg.get("part_re") else None

    def is_heading(para: str, page) -> dict | None:
        """A configured heading (or a Part heading) that this paragraph is."""
        bare = DISPUTE_RE.sub("", PAGE_RE.sub("", para)).strip()
        bare, _ = heading_notes(bare)
        for h in head_cfg:
            if str(h.get("page", page)) == str(page) and re.match(h["match"], bare):
                if h.get("sequence"):
                    # A heading that recurs (e.g. "The Fifth Dictum"): the title is the
                    # entry of `sequence` the OCR reads most like, or else the next
                    # one in order (OCR garbles the ordinals).
                    seq = h["sequence"]
                    nxt = seq_used.get(id(h), 0)
                    plain = re.sub(r"[^A-Za-z]+", " ", bare).strip().lower()
                    best = max(range(len(seq)), key=lambda k: difflib.SequenceMatcher(None, plain, seq[k].lower().replace("-", " ")).ratio())
                    ratio = difflib.SequenceMatcher(None, plain, seq[best].lower().replace("-", " ")).ratio()
                    k = best if ratio >= 0.9 and best >= nxt else nxt
                    title = seq[k] if k < len(seq) else f"{seq[-1]} (+{k})"
                    return {**h, "title": title, "_seq": id(h), "_k": k}
                return h
        if part_re:
            m = part_re.match(bare)
            if m:
                num = m.group(1).upper().replace("L", "I").replace("1", "I")
                ok = re.fullmatch(r"X{0,3}(IX|IV|V?I{0,3})", num) and num
                return {"level": 2, "title": f"Part {num}" if ok else "Part", "part": not ok}
        return None
    seq_used: dict[int, int] = {}  # sequence heading -> how many of its titles are used
    first_page = scfg.get("first_scan_page", 1)
    in_order = bool(scfg.get("note_marks_in_order"))
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    log = ChangeLog(t)
    disputes = read_disputes(t)
    dmap = {d["id"]: d for d in disputes}

    paras: list[str] = []  # each item is a paragraph; markers live inline
    notes: dict[str, str] = {}  # placeholder id -> note text
    last_note: str | None = None
    unplaced: list[str] = []
    for p in sorted((t.work / "clean").glob("p*.txt")):
        idx = int(p.stem[1:])
        if idx < first_page or not t.in_text(idx):
            continue
        page = t.source_page(idx)
        marker = f"[p. {page}]"
        text = p.read_text(encoding="utf-8")
        body_txt, _, notes_txt = text.partition(f"\n{NOTES_SEP}\n")
        page_paras = [s for s in body_txt.split("\n\n") if s.strip()]
        page_notes = [s.strip() for s in notes_txt.split("\n\n") if s.strip()]
        # Footnotes: put each note in place of its mark (as a placeholder for now).
        if in_order and page_notes:
            # A note mark OCR read as part of a disputed word ("Acsubofen*"):
            # take it out of the readings and put it after the word.
            def unmark(mm: re.Match) -> str:
                d = dmap.get(mm.group(1))
                if not d or d.get("status") != "open":
                    return mm.group(0)
                ends = {r.rstrip()[-1:] for r in (d["A"], d["B"]) if r.strip()}
                if len(ends) == 1 and (mark := ends.pop()) in "*†‡§+}{$":
                    d["A"], d["B"] = d["A"].rstrip()[:-1].rstrip(), d["B"].rstrip()[:-1].rstrip()
                    log.add("structure", page, "structure:footnote-mark", f"{mm.group(1)} …{mark}", mark)
                    return mm.group(0) + mark
                return mm.group(0)
            page_paras = [re.sub(r"\[\[(D\d{4})\]\]", unmark, pp) for pp in page_paras]
        pos = (0, 0)  # (paragraph, offset) of the last mark found on this page
        ordinal = 0  # how many notes have started on this page
        for k, note in enumerate(page_notes):
            dm = re.match(r"^\[\[(D\d{4})\]\]\s*", note)
            if dm and dm.group(1) in dmap:  # the note's mark itself is a disputed reading
                d = dmap[dm.group(1)]
                rm = next((NOTE_MARK.match(r) for r in (d["A"], d["B"]) if NOTE_MARK.match(r or "")), None)
                rest = [r.strip() for r in (d["A"], d["B"]) if r.strip() != rm.group().strip()] if rm else []
                if rm and all(len(r) <= 1 and not r.isalpha() for r in rest):
                    d.update(status="resolved", resolution=f"(footnote mark {rm.group(1)})")
                    log.add("structure", page, "structure:footnote-mark", dm.group(), rm.group(1))
                    note = rm.group(1) + " " + note[dm.end():]
            m = NOTE_MARK.match(note)
            ambiguous = None
            if not m and in_order:
                ambiguous = AMBIG_MARK.match(note)  # "*" read as a quote or bullet, or a continuation
                if not ambiguous and k == 0 and last_note and re.search(r"[.!?”\"’)]\s*$", notes[last_note]):
                    # The note before ended a sentence, and this one opens with a
                    # disputed word or a stray letter (its mark misread): a new note,
                    # if its mark can be found in the text.
                    ambiguous = re.match(r"^(?=\[\[D\d{4}\]\])()|^([TI1l]|44)\s(?=[A-Z])", note)
            if ambiguous:
                cls = ORDER[min(ordinal, len(ORDER) - 1)]
                found = find_ref(page_paras, pos, cls, words)
                if found:
                    m = ambiguous
                    dm2 = re.match(r"^\[\[(D\d{4})\]\]\s*", note)
                    d2 = dmap.get(dm2.group(1)) if dm2 else None
                    if d2 and not any(re.search(r"[A-Za-z]{2}", r or "") for r in (d2["A"], d2["B"])):
                        # the disputed "word" is only the misread mark itself
                        d2.update(status="resolved", resolution=f"(footnote mark {cls})")
                        note = note[dm2.end():]
                        m = re.match(r"^()", note)
                    log.add("structure", page, "structure:footnote-mark", ambiguous.group(1) or (dm2.group().strip() if dm2 else ""), cls)
            if not m:
                if last_note and k == 0:  # a note carried over from the page before
                    notes[last_note] += f" [np. {page}] " + note
                    log.add("structure", page, "structure:footnote-continued", "", note[:60])
                elif last_note and k > 0:  # a further paragraph of the note above
                    notes[last_note] += " " + note
                else:
                    unplaced.append(f"| {page} | (no mark) | {note} |")
                continue
            if in_order:  # the book numbers its notes * † ‡ § ‖ ¶ afresh on each page
                cls = ORDER[min(ordinal, len(ORDER) - 1)]
                ordinal += 1
            else:
                cls = MARK_CLASS.get(m.group(1), "*")
            body_note = note[m.end():].strip()
            found = find_ref(page_paras, pos, cls, words if in_order else None)
            if not found:
                unplaced.append(f"| {page} | {m.group(1)} | {note} |")
                last_note = None
                continue
            pi, mm = found
            nid = f"N{len(notes) + 1:04d}"
            notes[nid] = body_note
            last_note = nid
            ph = f"⟦{nid}⟧"
            para = page_paras[pi]
            page_paras[pi] = para[: mm.start()] + ph + para[mm.end():]
            pos = (pi, mm.start() + len(ph))
            log.add("structure", page, "structure:footnote", mm.group(), f"^[{body_note[:50]}…]")
        if not page_paras:
            continue
        head = page_paras[0].strip()
        if paras and not chap_re.match(head) and not is_heading(head, page):
            prev = paras[-1]
            m = re.search(r"(\w+)-$", prev)
            if m:
                first = re.match(r"([\w’']+)(\S*)(.*)$", head, re.S)
                if first:
                    joined = m.group(1) + first.group(1)
                    keep = joined.lower() not in words and f"{m.group(1)}-{first.group(1)}".lower() in words
                    merged = f"{m.group(1)}-{first.group(1)}" if keep else joined
                    log.add("structure", page, "clean:hyphen-page", f"{m.group(1)}-|{first.group(1)}", merged)
                    # The page marker goes after the rejoined word.
                    paras[-1] = prev[: m.start(1)] + merged + first.group(2) + " " + marker + first.group(3)
                    paras += page_paras[1:]
                    continue
            if not END_PUNCT.search(prev) or head[:1].islower():
                paras[-1] = prev + " " + marker + " " + head
                paras += page_paras[1:]
                continue
        page_paras[0] = marker + " " + head
        paras += page_paras
    paras = [re.sub(r"⟦(N\d{4})⟧", lambda m: "^[" + note_inline(notes[m.group(1)]) + "]", p) for p in paras]
    unplaced_path = t.work / "unplaced-notes.md"
    unplaced_path.write_text("# Notes whose mark was not found\n\n| page | mark | note |\n| --- | --- | --- |\n"
                             + "\n".join(unplaced) + "\n", encoding="utf-8")
    if unplaced:
        print(f"{len(unplaced)} notes not placed: see {unplaced_path}")

    # Headings and chapter table.
    out: list[str] = []
    chapters: list[dict] = []
    i = 0
    current_page = None
    pending = ""
    last_chapter_at = 0
    while i < len(paras):
        para = paras[i]
        pages_here = PAGE_RE.findall(para)
        bare = PAGE_RE.sub("", para).strip()
        head_ids = DISPUTE_RE.findall(bare)
        here = pages_here[0] if pages_here else current_page
        h = is_heading(para, here) if (head_cfg or part_re) else None
        if h and h.get("part"):
            # A Part whose numeral OCR lost: number it from the one before.
            prev = [x for x in out[last_chapter_at:] if x.startswith("## Part ")]
            n_part = (from_roman(prev[-1][8:]) if prev else 0) + 1
            h = {"level": 2, "title": f"Part {roman(n_part)}"}
        if h and h.get("_seq"):
            seq_used[h["_seq"]] = h["_k"] + 1
        if h:
            swallowed = [bare]
            for _ in range(h.get("absorb", 0)):  # heading set over several lines
                if i + 1 < len(paras):
                    nxt = PAGE_RE.sub("", paras[i + 1]).strip()
                    # OCR can run the last heading line into the body: take only
                    # the heading's own sentence and leave the body text in place.
                    m = re.match(r"^(.{1,100}?\.)\s+(\S.{40,})$", nxt, re.S) if len(nxt) > 120 else None
                    if m:
                        pages_here += PAGE_RE.findall(paras[i + 1])
                        swallowed.append(m.group(1))
                        paras[i + 1] = m.group(2)
                        break
                    i += 1
                    pages_here += PAGE_RE.findall(paras[i])
                    swallowed.append(nxt)
            before = " / ".join(swallowed)
            for did in DISPUTE_RE.findall(before):  # a misread heading no longer matters
                if did in dmap:
                    dmap[did].update(status="resolved", resolution=f"(heading set as “{h['title']}”)")
            if before != h["title"]:
                log.add("structure", here, "structure:heading", before, h["title"])
            _, hnotes = heading_notes(PAGE_RE.sub("", para).strip())  # a note on the heading stays on it
            if h.get("level", 1) == 1:
                if chapters:
                    chapters[-1]["last_page"] = str(current_page)
                chapters.append({"order": len(chapters) + 1, "number": h.get("number", ""), "title": h["title"],
                                 "first_page": str(here)})
                out.append(f"# {h['title']}{hnotes}")
                last_chapter_at = len(out)
            else:
                out.append(f"{'#' * h['level']} {h['title']}{hnotes}")
            if pages_here:
                pending = f"[p. {pages_here[0]}] "
                current_page = pages_here[-1]
            i += 1
            continue
        if not head_cfg and chap_re.match(DISPUTE_RE.sub("X", bare)):
            num = re.sub(r"(?i)^chapter\s+", "", bare).rstrip(".")
            title_txt = ""
            if scfg.get("renumber"):
                if re.match(r"(?i)^chap", bare):
                    n_chap = sum(1 for c in chapters if c["number"] not in ("", "Introduction")) + 1
                    num = roman(n_chap)
                else:
                    num = bare.rstrip(".").title()  # e.g. Introduction
                for did in head_ids:  # a garbled chapter number no longer matters
                    if did in dmap:
                        dmap[did].update(status="resolved", resolution=f"(chapter renumbered {num})")
                if num != re.sub(r"(?i)^chapter\s+", "", bare).rstrip("."):
                    log.add("structure", pages_here[0] if pages_here else current_page, "structure:renumber", bare, num)
            if i + 1 < len(paras):
                nxt = PAGE_RE.sub("", paras[i + 1]).strip()
                plain = DISPUTE_RE.sub("", nxt)
                if len(plain) < 80 and not plain.lstrip().startswith(("‘", "“", '"', "'")):
                    title_txt = title_case(nxt.rstrip("."))
                    i += 1
            start = pages_here[0] if pages_here else current_page
            out.append(f"# {num} · {title_txt}".rstrip(" ·"))
            if pages_here:
                pending = f"[p. {pages_here[0]}] "
            if chapters:
                chapters[-1]["last_page"] = str(current_page)
            chapters.append({"order": len(chapters) + 1, "number": num, "title": title_txt, "first_page": str(start)})
        else:
            out.append(pending + para)
            pending = ""
        if pages_here:
            current_page = pages_here[-1]
        i += 1
    if chapters:
        chapters[-1]["last_page"] = str(current_page)

    t.master.write_text("\n\n".join(out) + "\n", encoding="utf-8")
    write_chapters(t, chapters)
    write_disputes(t, disputes)
    print(f"master.md: {len(out)} blocks, {len(chapters)} chapters")


def write_chapters(t, chapters: list[dict]) -> None:
    """chapters.toml keeps per-chapter state. Status mirrors Notion's Chapters database."""
    old = {}
    path = t.dir / "chapters.toml"
    if path.exists():
        with open(path, "rb") as f:
            old = {c["order"]: c for c in tomllib.load(f).get("chapter", [])}
    lines = ["# One entry per chapter. status and signed_off mirror the Chapters database in Notion.\n",
             "# signed_off is set only after Jack signs the chapter off there.\n"]
    for c in chapters:
        prev = old.get(c["order"], {})
        lines += [
            "\n[[chapter]]\n",
            f"order = {c['order']}\n",
            f"number = \"{c['number']}\"\n",
            f"title = \"{c['title']}\"\n",
            f"first_page = \"{c['first_page']}\"\n",
            f"last_page = \"{c['last_page']}\"\n",
            f"status = \"{prev.get('status', 'Processing')}\"\n",
            f"signed_off = \"{prev.get('signed_off', '')}\"\n",
        ]
    path.write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
