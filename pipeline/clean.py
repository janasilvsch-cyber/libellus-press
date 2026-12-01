"""Stage 3a, Clean: the silent typographic fixes the edition standard allows.

    python pipeline/clean.py titles/LIB-T01-kybalion

Allowed silent fixes (Project Kit, section 2), and only these:
  * long s to s, and typographic ligatures to their letters
  * running heads and bare page numbers removed
  * line-end hyphens rejoined (when the joined word is a real word)
  * obvious printer's spacing (a space before ; : ! ? or inside brackets)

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
from common import ChangeLog, load_title  # noqa: E402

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


def is_display(s: str) -> bool:
    """A short all-capitals line (chapter number, chapter title) stands alone."""
    letters = re.sub(r"[^A-Za-z]", "", s)
    return 0 < len(s.strip()) < 60 and len(letters) >= 2 and letters.isupper()


def to_paragraphs(lines: list[str]) -> str:
    paras, cur = [], []
    for s in lines:
        if s.strip() and is_display(s):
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
    return "\n\n".join(paras) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    args = ap.parse_args()

    t = load_title(args.title)
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    head_res = [re.compile(p, re.I) for p in t.cfg.get("clean", {}).get("running_heads", [])]
    log = ChangeLog(t)
    src, dst = t.work / "collated", t.work / "clean"
    dst.mkdir(parents=True, exist_ok=True)
    pages = sorted(src.glob("p*.txt"))
    for p in pages:
        page = t.source_page(int(p.stem[1:]))
        text = fix_chars(p.read_text(encoding="utf-8"), page, log)
        lines = strip_heads(text.splitlines(), head_res, page, log)
        lines = [fix_spacing(s, page, log) for s in lines]
        lines = rejoin(lines, words, page, log)
        (dst / p.name).write_text(to_paragraphs(lines), encoding="utf-8")
    print(f"cleaned {len(pages)} pages -> {dst}")


if __name__ == "__main__":
    main()
