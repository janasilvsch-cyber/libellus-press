"""House style: typographic double quotes, and closed-up em dashes.

    python pipeline/quotes.py titles/LIB-012-kybalion --from-chapter 3 [--dry-run]

Books of this period set a double quote as two single quotes (‘‘ ... ’’), and
OCR reads them as pairs of single quotes, or with a speck (‘¢, ‘*). The
edition standard prints “ and ”. Each replacement is logged (rule
house:quotes) with the word it touched, so it can be checked and reversed.

An em dash that ended a line in the scan comes out with a space after it
("vibration— and"); the 1908 setting closes em dashes up, so the space is
removed (rule house:dash).

Book titles listed in title.toml [quotes] book_titles are set in italics
(rule house:title-italic), and a source line after a quotation becomes an
em dash and the italic title, closed up: “...wide.”—*The Kybalion*
(rule house:attribution).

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


def book_titles(text: str, titles: list[str], log) -> tuple[str, int]:
    """Titles of books in italics (house:title-italic), and the source line after a
    quotation set as an em dash and the title, closed up: “...wide.”—*The Kybalion*
    (house:attribution). The full stop the 1908 setting put after the source is
    dropped at the end of a paragraph and kept when the paragraph goes on."""
    n = 0

    def page(i: int) -> str:
        pg = re.findall(r"\[p\. ([^\]]+)\]", text[:i])
        return pg[-1] if pg else "?"

    for title in titles:
        tw = r"\s+".join(map(re.escape, title.split()))
        # Source lines: closing quote (or italics), any dash, the title, an optional full stop.
        attr = re.compile(rf"(?<=[”’*])[ \t]*[—–-][ \t]*\*?({tw})\*?(\.?)(?=([^\n]?))")
        out, last = [], 0
        for m in attr.finditer(text):
            rest = text[m.end():m.end() + 3]
            ends_para = not rest.strip(" \t") or rest.lstrip(" \t").startswith("\n")
            new = f"—*{title}*" + ("" if ends_para else m.group(2))
            if new != m.group():
                n += 1
                if log:
                    log.add("house", page(m.start()), "house:attribution", m.group(), new, who="quotes")
            out.append(text[last:m.start()] + new)
            last = m.end()
        out.append(text[last:])
        text = "".join(out)
        # Every other mention of the title, in italics. Headings are left alone.
        out, last = [], 0
        for m in re.finditer(rf"(?<![*\w]){tw}(?![*\w])", text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            if text.startswith("#", line_start):
                continue
            n += 1
            if log:
                log.add("house", page(m.start()), "house:title-italic", m.group(), f"*{title}*", who="quotes")
            out.append(text[last:m.start()] + f"*{title}*")
            last = m.end()
        out.append(text[last:])
        text = "".join(out)
    return text, n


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
    titles = t.cfg.get("quotes", {}).get("book_titles", [])
    if titles:
        text, k = book_titles("".join(parts), titles, log)
        parts = [text]
        n += k
    if not args.dry_run:
        t.master.write_text("".join(parts), encoding="utf-8")
    print(f"{n} words {'would change' if args.dry_run else 'changed and logged'}; {left} doubled single quotes left for review")


if __name__ == "__main__":
    main()
