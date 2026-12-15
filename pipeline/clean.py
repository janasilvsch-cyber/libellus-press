"""Stage 3a, Clean: the silent typographic fixes the edition standard allows.

    python pipeline/clean.py titles/LIB-012-kybalion

Allowed silent fixes (Project Kit, section 2), and only these:
  * long s to s, and typographic ligatures to their letters
  * running heads and bare page numbers removed
  * line-end hyphens rejoined (when the joined word is a real word)
  * obvious printer's spacing (a space before ; : ! ? or inside brackets)
  * the catchword at the foot of a page ("[Hermes"), which only repeats the
    first word of the next page
  * the printer's signature at the foot of a page ("B", "C 2"), with
    title.toml [clean] signature_re
Headings set in upper and lower case ("The Fifth Dictum.") are kept as their
own paragraph when they match a title.toml [clean] display pattern.

Footnotes (after a line @@NOTES@@, see ocr.py) are cleaned the same way and
kept apart, one note per paragraph, for structure.py.

"Silent" means silent in the printed book. Every one is still logged in
changes.log, so the master can always be traced back to the scan. Spelling,
meaning-bearing punctuation, capitals, italics and the author's notes are
never touched here.

Reads  work/collated/p0001.txt
Writes work/clean/p0001.txt  (paragraphs separated by a blank line)
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from collate import load_words  # noqa: E402
from common import ChangeLog, load_title, read_disputes, write_disputes  # noqa: E402

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st", "ſ": "s"}
FOLIO_RE = re.compile(r"^\s*[\[(]?\s*(\d{1,4}|[ivxlcdm]{1,7})\s*[\])]?\s*$", re.I)
SPACING_RE = re.compile(r"(\w) +([;:!?.,])(?=\s|$)|([(\[]) +| +([)\]])")


def strip_heads(lines: list[str], head_res: list[re.Pattern], page, log: ChangeLog) -> list[str]:
    def is_head(s: str) -> bool:
        return bool(FOLIO_RE.match(s)) or any(r.search(s) for r in head_res)

    body = list(lines)
    # Top: the first two non-blank lines can be a running head and/or a folio.
    for _ in range(2):
        i = next((k for k, s in enumerate(body) if s.strip()), None)
        if i is not None and is_head(body[i].strip()):
            log.add("clean", page, "clean:running-head", body[i].strip(), "")
            REMOVED_IDS.update(re.findall(r"\[\[(D\d{4,})\]\]", body[i]))
            body.pop(i)
    # Bottom: a bare folio.
    i = next((k for k in range(len(body) - 1, -1, -1) if body[k].strip()), None)
    if i is not None and FOLIO_RE.match(body[i]):
        log.add("clean", page, "clean:folio", body[i].strip(), "")
        body.pop(i)
    return body


def fix_chars(text: str, page, log: ChangeLog) -> str:
    for word in sorted(set(re.findall(r"\S*[" + "".join(LIGATURES) + r"]\S*", text))):
        fixed = word
        for k, v in LIGATURES.items():
            fixed = fixed.replace(k, v)
        rule = "clean:long-s" if "ſ" in word else "clean:ligature"
        n = text.count(word)
        text = text.replace(word, fixed)
        for _ in range(n):
            log.add("clean", page, rule, word, fixed)
    return text


def fix_spacing(line: str, page, log: ChangeLog) -> str:
    def rep(m: re.Match) -> str:
        if m.group(1):
            return m.group(1) + m.group(2)
        return m.group(3) or m.group(4)

    new = SPACING_RE.sub(rep, line)
    if new != line:
        log.add("clean", page, "clean:spacing", line.strip(), new.strip())
    return new


def rejoin(lines: list[str], words: set[str], page, log: ChangeLog) -> list[str]:
    """Join 'Her-' + 'metic' at line ends. Keep the hyphen for real compounds."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line is None:
            i += 1
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        m = re.search(r"(\w+)-$", line)
        if m and nxt and nxt.strip() and not line.endswith("--"):
            first = re.match(r"\s*([\w’']+)(\S*)(.*)$", nxt)
            if first:
                left, right, trail = m.group(1), first.group(1), first.group(2)
                joined = left + right
                compound = f"{left}-{right}"
                core = re.sub(r"[’']s$", "", joined.lower())
                if core in words or compound.lower() not in words:
                    merged, rule = joined, "clean:hyphen-join"
                else:
                    merged, rule = compound, "clean:hyphen-keep"
                log.add("clean", page, rule, f"{left}-|{right}", merged)
                line = line[: m.start(1)] + merged + trail
                lines[i + 1] = first.group(3).lstrip()
                if not lines[i + 1].strip():
                    lines[i + 1] = None  # consumed whole line; not a paragraph break
        if line is not None:
            out.append(line)
        i += 1
    return [s for s in out if s is not None]


NOTES_SEP = "@@NOTES@@"
CATCHWORD_RE = re.compile(r"^\s*(?:\d{1,2}\s+)?[\[{|]\s?[A-Za-z’'\-]+[.,;:]?\s*$")
NOTE_MARK_RE = re.compile(r"^\s*(\*|†|‡|§|‖|¶|\+|\|\|)\s?\S")


def strip_catchword(lines: list[str], page, log: ChangeLog) -> list[str]:
    i = next((k for k in range(len(lines) - 1, -1, -1) if lines[k].strip()), None)
    if i is not None and CATCHWORD_RE.match(lines[i]) :
        log.add("clean", page, "clean:catchword", lines[i].strip(), "")
        lines = lines[:i] + lines[i + 1:]
    return lines


def split_notes(lines: list[str]) -> list[str]:
    """One note per paragraph: a line that opens with a note mark starts a new note."""
    out: list[str] = []
    for s in lines:
        if NOTE_MARK_RE.match(s) and out and out[-1].strip():
            out.append("")
        out.append(s)
    return out


REMOVED_IDS: set[str] = set()  # disputed readings inside a running head that was removed
DISPLAY_RES: list[re.Pattern] = []  # title.toml [clean] display: headings set in upper and lower case


def is_display(s: str) -> bool:
    """A short all-capitals line (chapter number, chapter title) stands alone,
    as does a line matching one of the title's [clean] display patterns."""
    letters = re.sub(r"[^A-Za-z]", "", s)
    if 0 < len(s.strip()) < 60 and any(r.search(s.strip()) for r in DISPLAY_RES):
        return True
    return 0 < len(s.strip()) < 60 and len(letters) >= 2 and letters.isupper()


def strip_signature(lines: list[str], sig: re.Pattern | None, page, log: ChangeLog) -> list[str]:
    """The printer's signature ("B", "C 2") at the foot of a gathering's first page."""
    i = next((k for k in range(len(lines) - 1, -1, -1) if lines[k].strip()), None)
    if sig and i is not None and sig.match(lines[i].strip()):
        log.add("clean", page, "clean:signature", lines[i].strip(), "")
        lines = lines[:i] + lines[i + 1:]
    return lines


def to_paragraphs(lines: list[str], keep_display: bool = True) -> str:
    paras, cur = [], []
    for s in lines:
        if s.strip() and keep_display and is_display(s):
            if cur:
                paras.append(" ".join(cur))
                cur = []
            paras.append(s.strip())
        elif s.strip():
            cur.append(s.strip())
        elif cur:
            paras.append(" ".join(cur))
            cur = []
    if cur:
        paras.append(" ".join(cur))
    # OCR sometimes breaks a paragraph in two (around a drop capital, an
    # engraving or a note mark). A "paragraph" that stops mid-sentence and a
    # next one that goes on in lower case are one paragraph.
    joined: list[str] = []
    for p in paras:
        if joined and not re.search(r"[.!?:;”\"’')\]—]$", joined[-1]) and re.match(r"^[a-z]", p) \
                and not is_display(joined[-1]):
            joined[-1] += " " + p
        else:
            joined.append(p)
    return "\n\n".join(joined) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    args = ap.parse_args()

    t = load_title(args.title)
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    ccfg = t.cfg.get("clean", {})
    head_res = [re.compile(p, re.I) for p in ccfg.get("running_heads", [])]
    DISPLAY_RES[:] = [re.compile(p) for p in ccfg.get("display", [])]
    sig = re.compile(ccfg["signature_re"]) if ccfg.get("signature_re") else None
    log = ChangeLog(t)
    src, dst = t.work / "collated", t.work / "clean"
    dst.mkdir(parents=True, exist_ok=True)
    pages = sorted(src.glob("p*.txt"))
    for p in pages:
        if not t.in_text(int(p.stem[1:])):
            continue
        page = t.source_page(int(p.stem[1:]))
        text = fix_chars(p.read_text(encoding="utf-8"), page, log)
        lines = text.splitlines()
        notes: list[str] = []
        if NOTES_SEP in lines:
            k = lines.index(NOTES_SEP)
            lines, notes = lines[:k], lines[k + 1:]
        if notes:
            notes = strip_signature(notes, sig, page, log)
            notes = strip_catchword(notes, page, log)
        else:
            lines = strip_signature(lines, sig, page, log)
            lines = strip_catchword(lines, page, log)
        lines = strip_heads(lines, head_res, page, log)
        lines = [fix_spacing(s, page, log) for s in lines]
        lines = rejoin(lines, words, page, log)
        out = to_paragraphs(lines)
        if notes:
            notes = [fix_spacing(s, page, log) for s in notes]
            notes = rejoin(split_notes(notes), words, page, log)
            out += f"\n{NOTES_SEP}\n\n" + to_paragraphs([s for s in notes], keep_display=False)
        (dst / p.name).write_text(out, encoding="utf-8")
    if REMOVED_IDS:  # a misread folio no longer matters
        rows = read_disputes(t)
        for d in rows:
            if d["id"] in REMOVED_IDS and d["status"] == "open":
                d.update(status="resolved", resolution="(running head, removed)")
        write_disputes(t, rows)
    print(f"cleaned {len(pages)} pages -> {dst}")


if __name__ == "__main__":
    main()
