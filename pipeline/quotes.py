"""House style: typographic double quotes, and closed-up em dashes.

    python pipeline/quotes.py titles/LIB-012-kybalion --from-chapter 3 [--dry-run]

Books of this period set a double quote as two single quotes (‘‘ ... ’’), and
OCR reads them as pairs of single quotes, or with a speck (‘¢, ‘*). The
edition standard prints “ and ”. Each replacement is logged (rule
house:quotes) with the word it touched, so it can be checked and reversed.

An em dash that ended a line in the scan comes out with a space after it
("vibration— and"); the 1908 setting closes em dashes up, so the space is
removed (rule house:dash).

Single quotes and apostrophes are never touched.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title  # noqa: E402

# Opening: at the start of a word. Closing: at the end of one.
OPEN_RE = re.compile(r"(?<![\w’”])(?:‘‘|‘“|“‘|‘¢|‘\*|“\*|\*‘|‘“‘|“‘“|‘\*‘)(?=[\w‘“(\[])")
CLOSE_RE = re.compile(r"(?<=[\w.,;:!?’)\]—-])(?:’’|”’’|’”’|”’|’”)(?![\w])")


def fix(word: str) -> str:
    w = OPEN_RE.sub("“", word)
    return CLOSE_RE.sub("”", w)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--to-chapter", type=int, default=999, help="last chapter (order) to touch")
    ap.add_argument("--from-chapter", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    parts = re.split(r"(?m)^(# .*)$", t.master.read_text(encoding="utf-8"))
    log = None if args.dry_run else ChangeLog(t)
    n = 0
    left = 0
    for k in range(len(parts) // 2):
        if k + 1 < args.from_chapter or k + 1 > args.to_chapter:
            continue
        body = parts[2 + 2 * k]

        def close_dash(m: re.Match) -> str:
            nonlocal n
            pg = re.findall(r"\[p\. ([^\]]+)\]", body[:m.start()])
            n += 1
            if log:
                log.add("house", pg[-1] if pg else "?", "house:dash", m.group(), m.group().replace(" ", ""), who="quotes")
            return m.group().replace(" ", "")

        body = re.sub(r"\w[”’]?— (?=[\w“‘])|\w —(?=\w)", close_dash, body)

        def close_quote(m: re.Match) -> str:
            nonlocal n
            pg = re.findall(r"\[p\. ([^\]]+)\]", body[:m.start()])
            new = "“" if m.group("o") else "”"
            n += 1
            if log:
                log.add("house", pg[-1] if pg else "?", "house:quotes", m.group(), new, who="quotes")
            return new

        # A quote set off from its word by a thin space comes out of OCR as
        # "‘‘ Theatrum" or "Chemicum ’’": close it up as well.
        body = re.sub(r"(?<![\w’”])(?P<o>‘‘|‘“|“‘|“) (?=[\w‘(])"
                      r"|(?<=[\w.,;:!?)]) (?P<c>’’|”’|’”|”)(?=[\s\],;.)]|$)", close_quote, body)
        page = "?"
        out = []
        for tok in re.split(r"(\s+)", body):
            pm = re.search(r"\[p\. ([^\]]+)", "".join(out[-2:]) + tok)
            if pm:
                page = pm.group(1)
            new = fix(tok)
            if new != tok:
                n += 1
                if log:
                    log.add("house", page, "house:quotes", tok, new, who="quotes")
                elif n <= 40:
                    print(f"p.{page:>4}  {tok!r} -> {new!r}")
            left += len(re.findall(r"‘‘|’’", new))
            out.append(new)
        parts[2 + 2 * k] = "".join(out)
    if not args.dry_run:
        t.master.write_text("".join(parts), encoding="utf-8")
    print(f"{n} words {'would change' if args.dry_run else 'changed and logged'}; {left} doubled single quotes left for review")


if __name__ == "__main__":
    main()
