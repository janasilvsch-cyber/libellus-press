"""House style: modern capitalization. Lower-cases the capitals that period
books put on ordinary nouns and adjectives in mid-sentence ("the Mental
Plane of the Universe" -> "the mental plane of the universe").

    python pipeline/case.py titles/LIB-012-kybalion [--dry-run] [--report out.md]
                            [--from-chapter N] [--to-chapter N]

What is lower-cased: a word in Title case ("Plane", "Master-Key") that does
not start a sentence, a paragraph or a quotation, and that title.toml [case]
does not protect. Each change is logged (rule house:case) with the word as
printed and the page, so it can be checked and reversed.

Never touched:
  * headings (lines starting with #), [p. N] markers and [[D0001]] dispute markers
  * a word at the start of a paragraph or sentence (after . ! ? : or an em dash),
    or at the start of a quotation or parenthesis
  * words in capitals (THE ALL) and words with inner capitals (SuperMan)
  * the pronoun I and single letters
  * words in [case] keep (proper names: Hermes, Egypt, Kybalion, God ...)
  * text matched by a [case] keep_phrases regex ("The Kybalion", "Principle of \\w+")

The --report lists every word lower-cased, with counts and a sample line, so
words that should stay capitalized can be added to [case] keep before the
real run. Running it again after a sync is safe: it only changes what's left.
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title  # noqa: E402

WORD = re.compile(r"[A-Za-z][A-Za-z’'-]*")
MARKER = re.compile(r"\[p\. [^\]]+\]|\[\[D\d+\]\]")
# A Title-case word, or a hyphen compound of Title-case parts (Master-Key, Will-Power).
TITLE = re.compile(r"[A-Z][a-z’']*(?:-[A-Z]?[a-z’']+)*(?:’s|'s)?")
# What may stand between a sentence end and the next word: closing quotes and brackets.
OPENERS = "“‘(["
ENDERS = ".!?:—"


def starts_sentence(text: str, i: int) -> bool:
    """Does the word at text[i] begin a paragraph, sentence, quotation or parenthesis?"""
    j = i
    while True:
        # Step back over whitespace and markers.
        k = j
        while k > 0 and text[k - 1].isspace():
            if text[k - 1] == "\n" and k > 1 and text[k - 2] == "\n":
                return True  # blank line: paragraph start
            k -= 1
        m = re.search(r"(?:\[p\. [^\]]+\]|\[\[D\d+\]\])$", text[:k])
        if m:
            j = m.start()
            continue
        break
    if k == 0:
        return True
    prev = text[k - 1]
    if prev == "\n":
        return True
    if prev in OPENERS:
        return True
    # Closing quotes or brackets after sentence-ending punctuation: “... end.” Next
    while k > 0 and text[k - 1] in "”’)]":
        k -= 1
    return k > 0 and text[k - 1] in ENDERS


def protected_spans(text: str, phrases: list[str]) -> list[tuple[int, int]]:
    spans = []
    for p in phrases:
        spans += [(m.start(), m.end()) for m in re.finditer(p, text)]
    return spans


def lower_word(w: str) -> str:
    return "-".join(p[:1].lower() + p[1:] for p in w.split("-"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--from-chapter", type=int, default=1)
    ap.add_argument("--to-chapter", type=int, default=999)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", help="write a Markdown list of every word lower-cased")
    args = ap.parse_args()

    t = load_title(args.title)
    cfg = t.cfg.get("case", {})
    keep = {w.lower() for w in cfg.get("keep", [])}
    phrases = cfg.get("keep_phrases", [])

    parts = re.split(r"(?m)^(# .*)$", t.master.read_text(encoding="utf-8"))
    log = None if args.dry_run else ChangeLog(t)
    counts: collections.Counter = collections.Counter()
    sample: dict[str, str] = {}
    skipped_inner: collections.Counter = collections.Counter()
    n = 0
    for k in range(len(parts) // 2):
        if k + 1 < args.from_chapter or k + 1 > args.to_chapter:
            continue
        idx = 2 + 2 * k
        body = parts[idx]
        spans = protected_spans(body, phrases)
        out, last = [], 0
        for m in WORD.finditer(body):
            w = m.group()
            if not w[0].isupper() or len(w) == 1:
                continue
            if any(a <= m.start() < b for a, b in spans):
                continue
            if re.fullmatch(r"[A-Z’'-]+", w):
                continue  # capitals: THE ALL, display text
            base = re.sub(r"(’s|'s|’)$", "", w)
            if base.lower() in keep or base.split("-")[0].lower() in keep:
                continue
            if not TITLE.fullmatch(w):
                skipped_inner[w] += 1
                continue
            if starts_sentence(body, m.start()):
                continue
            new = lower_word(w)
            pg = re.findall(r"\[p\. ([^\]]+)\]", body[:m.start()])
            page = pg[-1] if pg else "?"
            n += 1
            counts[w] += 1
            if w not in sample:
                a = body.rfind("\n", 0, m.start()) + 1
                ctx = body[max(a, m.start() - 50):m.end() + 40].replace("\n", " ")
                sample[w] = f"p. {page}: …{MARKER.sub('', ctx).strip()}…"
            if log:
                log.add("house", page, "house:case", w, new, who="case")
            out.append(body[last:m.start()] + new)
            last = m.end()
        out.append(body[last:])
        parts[idx] = "".join(out)

    if args.report:
        rows = ["# Capitals lower-cased\n\n",
                f"{n} words in {len(counts)} forms. Add any that should stay capitalized to "
                "`[case] keep` in title.toml (or a phrase to `keep_phrases`) and run again.\n\n",
                "| Word | Times | First place |\n| --- | --- | --- |\n"]
        for w, c in counts.most_common():
            rows.append(f"| {w} | {c} | {sample[w].replace('|', '/')} |\n")
        if skipped_inner:
            rows.append("\n## Left alone (inner capitals, check by hand)\n\n")
            rows.append(", ".join(f"{w} ({c})" for w, c in skipped_inner.most_common()) + "\n")
        Path(args.report).write_text("".join(rows), encoding="utf-8")
    if not args.dry_run:
        t.master.write_text("".join(parts), encoding="utf-8")
    print(f"{n} words {'would be lower-cased' if args.dry_run else 'lower-cased and logged'} "
          f"({len(counts)} forms); {sum(skipped_inner.values())} with inner capitals left alone")


if __name__ == "__main__":
    main()
