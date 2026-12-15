"""Drop capitals: restore the big initial letter OCR loses at the start of a section.

    python pipeline/dropcaps.py titles/LIB-001-virgin-of-the-world path/to/witness.txt [--dry-run]

A section that opens with a drop capital ("T" two lines high, then "HE soul
is ...") usually comes out of OCR as "HE soul is", or "T HE soul is". For
each paragraph that opens a work, a Part or an essay, the first word is
checked against a witness text (another transcription or OCR of the book):
if the witness reads the same opening with one more capital letter in front
("THE soul is"), that letter is restored. Logged with rule witness:drop-cap.
Nothing is changed where the witness doesn't settle it; those are left for
the AI pass and Jack.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from collate import core  # noqa: E402
from common import ChangeLog, PAGE_RE, load_title  # noqa: E402


def keys(s: str) -> list[str]:
    return [core(w).lower() for w in s.split() if core(w)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("witness")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    wit = " " + " ".join(keys(Path(args.witness).read_text(encoding="utf-8", errors="replace"))) + " "
    blocks = t.master.read_text(encoding="utf-8").split("\n\n")
    log = None if args.dry_run else ChangeLog(t)
    page = "?"
    n = 0
    after_heading = False
    for k, b in enumerate(blocks):
        pages = PAGE_RE.findall(b)
        if b.lstrip().startswith("#"):
            after_heading = True
            continue
        if not after_heading:
            if pages:
                page = pages[-1]
            continue
        bare = PAGE_RE.sub("", b).strip()
        if len(bare) < 45 and not re.match(r"^[A-Z]?\s?[A-Z]{1,12}\s+[a-z]", bare):
            # a speaker ("Hermes:") or a sub-title between the heading and the text
            if pages:
                page = pages[-1]
            continue
        after_heading = False
        m = re.match(r"^((?:\[p\. [^\]]+\]\s*)?)(?:([A-Z])\s)?([A-Z]{1,12})([’'.,;:]?)(\s+)(.*)$", b, re.S)
        if not m:
            if pages:
                page = pages[-1]
            continue
        lead, split_letter, word, punct, sp, rest = m.groups()
        here = PAGE_RE.findall(lead)[0] if PAGE_RE.findall(lead) else page
        nxt = keys(rest)[:3]
        if len(nxt) < 3:
            continue
        ours = " " + " ".join([((split_letter or "") + word).lower()] + nxt) + " "
        fixed = None
        if split_letter:  # "T HE soul": the letters are there, only spaced apart
            if ours in wit:
                fixed = split_letter + word
        elif ours not in wit:
            hits = [L for L in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if " " + " ".join([(L + word).lower()] + nxt) + " " in wit]
            if len(hits) == 1:
                fixed = hits[0] + word
        if fixed:
            before = ((split_letter + " ") if split_letter else "") + word
            blocks[k] = lead + fixed + punct + sp + rest
            n += 1
            if log:
                log.add("witness", here, "witness:drop-cap", before, fixed, who="witness")
            else:
                print(f"p. {here}: {before!r} -> {fixed!r}")
        if pages:
            page = pages[-1]
    if not args.dry_run:
        t.master.write_text("\n\n".join(blocks), encoding="utf-8")
    print(f"{n} drop capitals {'would be ' if args.dry_run else ''}restored")


if __name__ == "__main__":
    main()
