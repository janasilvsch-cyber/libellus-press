"""House style: modern capitalization. Lower-cases the capitals that period
books put on ordinary nouns and adjectives in mid-sentence ("the Mental
Plane of the Universe" -> "the mental plane of the universe").

    python pipeline/case.py titles/LIB-012-kybalion [--dry-run] [--report out.md]
                            [--from-chapter N] [--to-chapter N]

What is lower-cased: a word in Title case ("Plane", "Master-Key") that does
not start a sentence, a paragraph or a quotation, and that title.toml [case]
does not protect. Each change is logged (rule house:case) with the word as
printed and the page, so it can be checked and reversed.

Words printed in capitals (THE ALL IS MIND) get the same treatment, logged as
house:caps: lower-case, except a [case] keep word (THE ALL -> the All), the
first word of a sentence, and the names of the principles (THE PRINCIPLE OF
GENDER -> The Principle of Gender). [case] caps_map gives a fixed form for a
phrase ("THREE INITIATES" = "Three Initiates"). Capitals used for emphasis
(PRESSING HIS LIPS TIGHTLY TOGETHER) are set in italics first, logged as
house:emphasis; set [case] caps_emphasis = "none" to turn that off. Capitals
that open a paragraph (small capitals after a drop capital: “HAVING thus
spoken”) and a line standing alone in capitals are not emphasis; they are
only given ordinary case. [case] skip_footnotes = true leaves notes as printed
(they cite book titles).

Never touched:
  * headings (lines starting with #), [p. N] markers and [[D0001]] dispute markers
  * a word at the start of a paragraph or sentence (after . ! ? : or an em dash),
    or at the start of a quotation or parenthesis
  * words with inner capitals (SuperMan), and roman numerals (VII.)
  * the pronoun I and single letters
  * proper names: pipeline/data/case-keep.txt (God, Hermes, Egypt ... for every
    title) plus the title's own names in title.toml [case] keep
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
    while j > 0 and text[j - 1] == "*":
        j -= 1  # italics we added around a run of capitals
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
    while k > 0 and text[k - 1] in "”’)]*":
        k -= 1
    return k > 0 and text[k - 1] in ENDERS


def protected_spans(text: str, phrases: list[str]) -> list[tuple[int, int]]:
    spans = []
    for p in phrases:
        spans += [(m.start(), m.end()) for m in re.finditer(p, text)]
    return spans


def lower_word(w: str) -> str:
    return "-".join(p[:1].lower() + p[1:] for p in w.split("-"))


SHARED_KEEP = Path(__file__).parent / "data" / "case-keep.txt"


def shared_keep() -> set[str]:
    """Names kept capitalized for every title (pipeline/data/case-keep.txt)."""
    if not SHARED_KEEP.exists():
        return set()
    return {ln.split("#")[0].strip().lower() for ln in SHARED_KEEP.read_text(encoding="utf-8").splitlines()} - {""}


PRONOUNS = {"he", "his", "him", "himself", "thou", "thee", "thy", "thine", "who", "whom", "whose",
            "it", "its", "itself"}
ROMAN_RE = re.compile(r"[IVXLC]+")


def from_caps(body: str, m: re.Match, w: str, keep: set, caps_map: dict, title_pos: set) -> str | None:
    """Modern form of a word printed in capitals (THE ALL -> the All), or None to leave it."""
    if ROMAN_RE.fullmatch(w):
        return None  # chapter and list numbers: II., VII.
    # Phrases with a fixed modern form (title.toml [case] caps_map), e.g. a signature.
    for caps, cased in caps_map.items():
        cw, nw = caps.split(), cased.split()
        for k, part in enumerate(cw):
            if part == w:
                a = m.start()
                # Walk back k words and check the whole phrase is here.
                pre = re.findall(r"[A-Z’'-]+", body[max(0, a - 80):a])[-k:] if k else []
                post = re.findall(r"[A-Z’'-]+", body[m.end():m.end() + 80])[:len(cw) - k - 1]
                if pre + [w] + post == cw:
                    return nw[k]
    base = re.sub(r"(’S|'S)$", "", w)
    # A pronoun in capitals is emphasis, not reverence (PRESSING HIS LIPS): only
    # a mid-sentence capital (His) marks God, so the keep list doesn't apply here.
    named = base.lower() in keep or base.split("-")[0].lower() in keep
    cap = ((named and base.lower() not in PRONOUNS) or m.start() in title_pos
           or starts_sentence(body, m.start()))
    low = w.lower()
    return "-".join(p[:1].upper() + p[1:] for p in low.split("-")) if cap else low


# A run of words in capitals. It may cross a line break inside a paragraph, never a blank line or a heading.
CAPS_RUN = re.compile(r"\b[A-Z][A-Z’'-]*\b(?:(?:[ \t,;]|\n(?![ \t]*\n)(?![ \t]*#)|\[p\. [^\]]+\]|\[\[D\d+\]\])+[A-Z][A-Z’'-]*\b)*")


def footnote_spans(text: str) -> list[tuple[int, int]]:
    """Spans of Markdown footnotes ^[...], brackets inside counted."""
    spans = []
    for m in re.finditer(r"\^\[", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"[": 1, "]": -1}.get(text[i], 0)
            i += 1
        spans.append((m.start(), i))
    return spans


def italicize_caps(body: str, caps_map: dict, log, counter: list, skip: list) -> str:
    """Words printed in capitals for emphasis are set in italics: PRESSING HIS LIPS -> *PRESSING HIS LIPS*
    (lower-cased afterwards). Names are not emphasis: THE ALL, the principle headings,
    roman numerals, single letters and the [case] caps_map phrases are left as they are."""
    out, last = [], 0
    for m in CAPS_RUN.finditer(body):
        run = m.group()
        words = re.findall(r"[A-Z][A-Z’'-]*", run)
        if all(len(w) == 1 or ROMAN_RE.fullmatch(w) or w in ("THE", "ALL") for w in words):
            continue
        if "PRINCIPLE" in words or any(run.split() == k.split() for k in caps_map):
            continue
        line_start = body.rfind("\n", 0, m.start()) + 1
        if body.startswith("#", line_start) or any(a <= m.start() < b for a, b in skip):
            continue
        # Small capitals that open a paragraph or section (“HAVING thus spoken”), or a
        # line all in capitals standing alone (a subheading): not emphasis.
        before = MARKER.sub("", body[line_start:m.start()]).strip(" \t*_.:,")
        prev_blank = body[:line_start].rstrip(" \t").endswith("\n\n") or line_start == 0
        after = body[m.end():body.find("\n", m.end()) if "\n" in body[m.end():] else len(body)]
        if not before and prev_blank:
            continue
        if not before and not after.strip(" \t.:"):
            continue
        if body[m.end():m.end() + 1] == "*" or body[m.start() - 1:m.start()] == "*":
            continue  # already in italics
        pg = re.findall(r"\[p\. ([^\]]+)\]", body[:m.start()])
        if log:
            log.add("house", pg[-1] if pg else "?", "house:emphasis", run, f"*{run}*", who="case")
        counter[0] += 1
        out.append(body[last:m.start()] + f"*{run}*")
        last = m.end()
    out.append(body[last:])
    return "".join(out)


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
    keep = shared_keep() | {w.lower() for w in cfg.get("keep", [])}
    phrases = cfg.get("keep_phrases", [])
    caps_map = cfg.get("caps_map", {})
    # A caps_map form with capitals stays as given on later runs.
    phrases = phrases + [re.escape(v) for v in caps_map.values() if v != v.lower()]
    phrases.append(r"(?m)^#+ .*$")  # headings of any level (## Part I)

    parts = re.split(r"(?m)^(# .*)$", t.master.read_text(encoding="utf-8"))
    log = None if args.dry_run else ChangeLog(t)
    counts: collections.Counter = collections.Counter()
    sample: dict[str, str] = {}
    skipped_inner: collections.Counter = collections.Counter()
    n = 0
    emph = [0]
    for k in range(len(parts) // 2):
        if k + 1 < args.from_chapter or k + 1 > args.to_chapter:
            continue
        idx = 2 + 2 * k
        body = parts[idx]
        notes = footnote_spans(body) if cfg.get("skip_footnotes") else []
        if cfg.get("caps_emphasis", "italic") == "italic":
            body = italicize_caps(body, caps_map, log, emph, notes)
            notes = footnote_spans(body) if notes else []
        spans = protected_spans(body, phrases) + notes
        # Words in capitals that keep a capital letter: the names of the principles.
        title_pos = set()
        for pm in re.finditer(r"\bPRINCIPLES? OF [A-Z]+(?: AND [A-Z]+)?", body):
            title_pos |= {w.start() for w in WORD.finditer(body, pm.start(), pm.end()) if w.group() not in ("OF", "AND")}
        out, last = [], 0
        for m in WORD.finditer(body):
            w = m.group()
            if not w[0].isupper() or len(w) == 1:
                continue
            if any(a <= m.start() < b for a, b in spans):
                continue
            if re.fullmatch(r"[A-Z’'-]+", w):
                new = from_caps(body, m, w, keep, caps_map, title_pos)
                if new is None or new == w:
                    continue
                rule = "house:caps"
                pg = re.findall(r"\[p\. ([^\]]+)\]", body[:m.start()])
                page = pg[-1] if pg else "?"
                n += 1
                counts[w] += 1
                sample.setdefault(w, f"p. {page}: …{MARKER.sub('', body[max(0, m.start() - 50):m.end() + 40]).strip()}…".replace("\n", " "))
                if log:
                    log.add("house", page, rule, w, new, who="case")
                out.append(body[last:m.start()] + new)
                last = m.end()
                continue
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
          f"({len(counts)} forms); {emph[0]} runs of capitals set in italics; {sum(skipped_inner.values())} with inner capitals left alone")


if __name__ == "__main__":
    main()
