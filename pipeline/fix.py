"""Logged hand corrections to master.md (by Claude or Jack), one page at a time.

    python pipeline/fix.py titles/LIB-001-virgin-of-the-world --page 12 \
        --old "Thou ht." --new "Thought." --rule ai:reading --why "letter g lost in both OCR passes"
    python pipeline/fix.py titles/LIB-001-virgin-of-the-world --batch fixes.tsv [--dry-run]

For corrections that are not disputed readings: a word both OCR passes got
wrong, a heading OCR lost, a footnote whose mark could not be found. Each one is
read from the page image first, then made here so it is logged in
changes.log (stage "ai" for Claude, "jack" for Jack) and shown in yellow on the
review PDF for Jack to check. Disputed readings are never closed here: they go
through the review PDF and sync.py.

The old text must occur exactly once on that source page of master.md (from
its [p. N] marker to the next one). A batch file is tab-separated:

    page<TAB>old<TAB>new<TAB>rule<TAB>why

Escapes \\n and \\t are allowed in old and new (e.g. "\\n\\n## Part II\\n\\n" to
start a heading).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title  # noqa: E402


def page_span(master: str, page: str) -> tuple[int, int] | None:
    m = re.search(rf"\[p\. {re.escape(str(page))}\]", master)
    if not m:
        return None
    nxt = re.search(r"\[p\. [^\]]+\]", master[m.end():])
    return m.start(), (m.end() + nxt.start()) if nxt else len(master)


def apply(master: str, page: str, old: str, new: str) -> tuple[str, str | None]:
    span = page_span(master, page)
    if not span:
        return master, f"no [p. {page}] marker"
    s, e = span
    chunk = master[s:e]
    n = chunk.count(old)
    if n != 1:
        return master, f"found {n} times on p. {page}"
    return master[:s] + chunk.replace(old, new, 1) + master[e:], None


def unesc(s: str) -> str:
    return s.replace("\\n", "\n").replace("\\t", "\t")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--page")
    ap.add_argument("--old")
    ap.add_argument("--new")
    ap.add_argument("--rule", default="ai:reading")
    ap.add_argument("--why", default="")
    ap.add_argument("--batch", help="tab-separated file: page, old, new, rule, why")
    ap.add_argument("--who", default="claude", help="claude (stage ai) or Jack (stage jack)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    master = t.master.read_text(encoding="utf-8")
    items = []
    if args.batch:
        for ln in Path(args.batch).read_text(encoding="utf-8").splitlines():
            if not ln.strip() or ln.startswith("#"):
                continue
            cells = ln.split("\t") + ["", "", "", "", ""]
            items.append((cells[0].strip(), unesc(cells[1]), unesc(cells[2]), cells[3].strip() or args.rule, cells[4].strip()))
    else:
        if not (args.page and args.old is not None and args.new is not None):
            sys.exit("give --page, --old and --new, or --batch")
        items.append((args.page, unesc(args.old), unesc(args.new), args.rule, args.why))
    log = ChangeLog(t)
    stage = "jack" if args.who.lower() == "jack" else "ai"
    done = failed = 0
    for page, old, new, rule, why in items:
        master2, err = apply(master, page, old, new)
        if err:
            failed += 1
            print(f"NOT APPLIED p. {page}: {old[:50]!r} ({err})")
            continue
        master = master2
        done += 1
        if not args.dry_run:
            log.add(stage, page, rule + (f" ({why})" if why else ""), old, new, who=args.who)
    if not args.dry_run:
        t.master.write_text(master, encoding="utf-8")
    print(f"{done} {'would be ' if args.dry_run else ''}applied and logged, {failed} not applied")


if __name__ == "__main__":
    main()
