"""Stage 3b, Third witness: check master.md against an independent OCR of the same copy.

    python pipeline/witness.py titles/LIB-012-kybalion path/to/ia-ocr.txt --from-chapter 3 [--dry-run]

Our two OCR passes are both Tesseract, so they can agree on the same wrong
reading ("seribe"). A third OCR made by a different engine (for The Kybalion,
the Internet Archive's text of the same BYU copy) catches many of those.

The witness is aligned with master.md chapter by chapter. Where they differ:

  * If our reading has a word that is not in the dictionary, or a stray
    symbol, and the witness has dictionary words that look like it, the
    witness reading is taken. Logged with rule witness:dictionary.
  * If our reading is only stray symbols (| < @ é ...) and the witness has
    nothing there, the symbols are dropped. Logged with rule witness:speck.
  * At each open disputed reading, the witness's words are written into the
    AI proposal column, so Jack sees a third reading. Disputes stay open.
  * Where both readings are real words ("it" / "if"), nothing is changed:
    the witness has its own errors, and Jack's read beside the scan decides.
    These are counted and listed with --report.

Chapters before --from-chapter are left alone (e.g. a chapter Jack is
already reviewing, so his marks still match the text).
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from collate import core, is_word, load_words  # noqa: E402
from common import ChangeLog, load_title, read_disputes, write_disputes  # noqa: E402

CHAPTER_HEAD_RE = re.compile(r"^(?:\S{0,4}\s*)?(CHAP\w{3}\s+\S{1,6}|INT\w{3,6}TION\.?)\s*$")
RUNNING_HEAD_RE = re.compile(r"^(\d{1,3}\s+.{0,40}|.{0,40}\s+\d{1,3}|\d{1,3}|The Ky[bh]alion\.?,?)$")
MARK_RE = re.compile(r"\[p\. [^\]]+\]|\[\[D\d{4,}\]\]")
GARBAGE_RE = re.compile(r"[|<>@\\{}©¢®§«»^~_]|^[éèàç]$")
QUOTES = "‘’“”\"'*"


def witness_chapters(text: str, words: set[str]) -> list[str]:
    """Split the witness OCR into chapters (index 0 = Introduction) as plain word text."""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if CHAPTER_HEAD_RE.match(ln.strip())]
    chapters = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(lines)
        body = [ln.strip() for ln in lines[s + 1:e] if ln.strip() and not RUNNING_HEAD_RE.match(ln.strip())]
        # Rejoin words hyphenated at line end when the joined form is a word.
        out = ""
        for ln in body:
            if out.endswith("-"):
                left = out.rsplit(None, 1)[-1][:-1]
                right = ln.split(None, 1)[0] if ln.split() else ""
                if is_word(core(left) + core(right), words):
                    out = out[:-1] + ln
                    continue
                out += ln
                continue
            out += (" " if out else "") + ln
        chapters.append(out)
    return chapters


def key(tok: str) -> str:
    return core(tok.strip(QUOTES)).lower()


def is_bad(tok: str, words: set[str]) -> bool:
    if MARK_RE.fullmatch(tok):
        return False
    if GARBAGE_RE.search(tok):
        return True
    return not is_word(tok.strip(QUOTES + "?"), words)


def looks_like(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(a=a.lower(), b=b.lower()).ratio() >= 0.6


def splice(mtok: str, wtok: str) -> str:
    """Put the witness's letters inside our token's punctuation frame."""
    c = core(mtok)
    if not c:
        return wtok
    return mtok.replace(c, core(wtok) or c, 1)


def process_chapter(body: str, wit: str, words: set[str]):
    """Return (new body, changes, dispute proposals, word-vs-word differences)."""
    spans = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", body)]
    mtoks = [s[2] for s in spans]
    wtoks = wit.split()
    mk = [t if MARK_RE.fullmatch(t) else key(t) for t in mtoks]
    # Page markers are two tokens ("[p." "77]"); give them keys that never match.
    mk = [f"\0{i}" if t.startswith("[p.") or re.fullmatch(r"[^\s\]]+\]", t) else k for i, (t, k) in enumerate(zip(mtoks, mk))]
    wk = [key(t) for t in wtoks]
    sm = difflib.SequenceMatcher(a=mk, b=wk, autojunk=False)
    edits = []  # (start, end, new, rule, before)
    proposals = {}
    real_diffs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        ours = list(range(i1, i2))
        theirs = wtoks[j1:j2]
        disp = [mtoks[i] for i in ours if re.fullmatch(r"\[\[D\d{4,}\]\]", mtoks[i])]
        if disp:
            proposals[disp[0][2:-2]] = " ".join(theirs) if len(theirs) <= 6 else ""
            continue
        if any(mtoks[i].startswith("[p.") or mtoks[i].endswith("]") for i in ours):
            continue  # don't edit across a page marker
        bad = [i for i in ours if is_bad(mtoks[i], words) and "—" not in mtoks[i]]
        if len(ours) == len(theirs) and len(ours) > 3:
            # A longer stretch with several differences: pair the words one to
            # one and fix only our non-words whose witness word looks like them.
            for i, w in zip(ours, theirs):
                if i in bad and is_word(w.strip(QUOTES), words) and core(w) and looks_like(core(mtoks[i]), core(w)):
                    s, e = spans[i][0], spans[i][1]
                    edits.append((s, e, splice(mtoks[i], w), "witness:dictionary", body[s:e]))
            continue
        if len(ours) > 3 or len(theirs) > 3:
            continue  # long differences are alignment noise or real omissions: leave for Jack
        if not bad:
            if ours and theirs and all(is_word(t.strip(QUOTES), words) for t in theirs):
                real_diffs.append((" ".join(mtoks[i] for i in ours), " ".join(theirs)))
            continue
        if not theirs:
            if all(GARBAGE_RE.search(mtoks[i]) and not core(mtoks[i]).isalpha() or len(core(mtoks[i])) <= 1 and GARBAGE_RE.search(mtoks[i]) for i in ours):
                s, e = spans[ours[0]][0], spans[ours[-1]][1]
                edits.append((s, e, "", "witness:speck", body[s:e]))
            continue
        if not all(is_word(t.strip(QUOTES), words) and core(t) for t in theirs):
            continue
        ours_core = "".join(core(mtoks[i]) for i in ours)
        theirs_core = "".join(core(t) for t in theirs)
        if not looks_like(ours_core, theirs_core):
            continue
        if len(ours) == len(theirs):
            new = [splice(mtoks[i], t) if i in bad or key(mtoks[i]) != key(t) else mtoks[i] for i, t in zip(ours, theirs)]
        elif len(ours) == 1:
            new = [splice(mtoks[ours[0]], " ".join(core(t) for t in theirs))]
        else:
            # e.g. "Andso" vs "And so", or "to-perceive" vs "to perceive"
            lead = re.match(r"^[^A-Za-z0-9]*", mtoks[ours[0]]).group()
            trail = re.search(r"[^A-Za-z0-9]*$", mtoks[ours[-1]]).group()
            new = [lead + " ".join(core(t) for t in theirs) + trail]
        s, e = spans[ours[0]][0], spans[ours[-1]][1]
        after = " ".join(new)
        if after != body[s:e]:
            edits.append((s, e, after, "witness:dictionary", body[s:e]))
    out = body
    for s, e, new, rule, before in sorted(edits, reverse=True):
        out = out[:s] + new + out[e:]
        if not new:
            out = re.sub(r"  +", " ", out)
    return out, edits, proposals, real_diffs


def page_of(body: str, pos: int, default: str) -> str:
    pages = [m.group(1) for m in re.finditer(r"\[p\. ([^\]]+)\]", body[:pos])]
    return pages[-1] if pages else default


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("witness", help="plain-text OCR of the same copy by another engine")
    ap.add_argument("--to-chapter", type=int, default=999, help="last chapter (order) to touch")
    ap.add_argument("--from-chapter", type=int, default=1, help="first chapter (order in chapters.toml) to touch")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", help="write a word-vs-word difference list here")
    args = ap.parse_args()

    t = load_title(args.title)
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    wit = witness_chapters(Path(args.witness).read_text(encoding="utf-8", errors="replace"), words)
    text = t.master.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^(# .*)$", text)  # [pre, head1, body1, head2, body2, ...]
    heads = parts[1::2]
    if len(heads) != len(wit):
        sys.exit(f"master has {len(heads)} chapters but the witness has {len(wit)}; check the chapter heading pattern")
    log = None if args.dry_run else ChangeLog(t)
    disputes = read_disputes(t)
    by_id = {d["id"]: d for d in disputes}
    n_edit = n_prop = 0
    report = []
    for k in range(len(heads)):
        order = k + 1
        if order < args.from_chapter or order > args.to_chapter:
            continue
        body = parts[2 + 2 * k]
        new, edits, props, diffs = process_chapter(body, wit[k], words)
        first_page = page_of(body, len(body), "?")
        for s, e, after, rule, before in sorted(edits):
            n_edit += 1
            if log:
                log.add("witness", page_of(body, s, first_page), rule, before, after, who="witness")
            else:
                print(f"{heads[k][:30]:30}  p.{page_of(body, s, '?'):>4}  {rule:20} {before!r} -> {after!r}")
        for did, reading in props.items():
            d = by_id.get(did)
            if d and d["status"] == "open" and reading and not d["proposal"]:
                d["proposal"] = f"Witness (IA OCR) reads: {reading}"
                n_prop += 1
        report += [(heads[k], a, b) for a, b in diffs]
        parts[2 + 2 * k] = new
    if not args.dry_run:
        t.master.write_text("".join(parts), encoding="utf-8")
        write_disputes(t, disputes)
    if args.report:
        Path(args.report).write_text("".join(f"{h}\tours: {a}\twitness: {b}\n" for h, a, b in report), encoding="utf-8")
    print(f"{n_edit} changes {'proposed' if args.dry_run else 'made and logged'}, {n_prop} dispute proposals, "
          f"{len(report)} word-vs-word differences left for Jack")


if __name__ == "__main__":
    main()
