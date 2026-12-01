"""Stage 2, Collate: compare the two OCR passes word by word.

    python pipeline/collate.py titles/LIB-T01-kybalion

Where both passes agree, the text is taken as read. Where they disagree:

  * If one reading is all dictionary words (or the title's own word list)
    and the other is not, the dictionary reading is taken. This is a
    "confident fix" and is logged in changes.log with who = collate.
  * If one pass adds a lone speck of punctuation the other doesn't have,
    the speck is dropped and logged.
  * Anything else becomes a disputed reading: the text gets a marker
    [[D0001]] and disputes.md gets a row with both readings. A Claude
    session then looks at the page image and writes an AI proposal; Jack
    decides on the review PDF.

Reads  work/ocr/A/*.txt and work/ocr/B/*.txt
Writes work/collated/p0001.txt, disputes.md, changes.log
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title, read_disputes, write_disputes  # noqa: E402

WORDS_FILE = Path(__file__).parent / "data" / "words.txt"
TOKEN_RE = re.compile(r"\n|[^\s]+")
SPECK_RE = re.compile(r"^[^A-Za-z0-9]{1,3}$")


SHORT_WORDS = set("a i o am an as at be by do go he if in is it me my no of oh on or ox so to up us we ye".split())


def core(tok: str) -> str:
    return re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", tok)


def load_words(extra: list[str]) -> set[str]:
    words = set(WORDS_FILE.read_text(encoding="utf-8").split())
    words.update(w.lower() for w in extra)
    return words


def tokens(text: str) -> list[str]:
    # Keep line breaks as tokens so the cleaning stage can still see lines.
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return TOKEN_RE.findall(text)


def is_word(tok: str, words: set[str]) -> bool:
    if tok == "\n":
        return True
    core = tok.strip(".,;:!?\"'()[]—–-‘’“”*")
    if not core:
        return True  # bare punctuation
    if core.isdigit() or re.fullmatch(r"[IVXLCDM]+", core):
        return True
    low = core.lower().replace("’", "'")
    if len(low) <= 2:
        # Two-letter dictionary entries ("oe", "ae") are mostly OCR specks.
        return low in SHORT_WORDS
    if low in words:
        return True
    # Hyphenated compounds and line-end fragments: check the parts.
    parts = [p for p in re.split(r"[-–—]", low) if p]
    return bool(parts) and all(p in words for p in parts)


def collate_page(a: str, b: str, words: set[str], long_s: bool = False):
    """Return (output tokens, auto-fixes, disputes) for one page."""
    ta, tb = tokens(a), tokens(b)
    sm = difflib.SequenceMatcher(a=ta, b=tb, autojunk=False)
    out: list[str] = []
    fixes: list[tuple[str, str, str]] = []  # (rule, before(A), after)
    disputes: list[tuple[str, str]] = []  # (A, B)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        sa, sb = ta[i1:i2], tb[j1:j2]
        if op == "equal":
            out += sa
            continue
        ra = " ".join(t for t in sa if t != "\n")
        rb = " ".join(t for t in sb if t != "\n")
        if ra == rb:  # only line breaks differ: keep pass A's lines
            out += sa
            continue
        # Pass B alone adds something. Pass A is the primary reading, so it
        # stands unless B found a run of real words that A seems to have lost.
        if not ra:
            real = [x for x in rb.split() if len(core(x)) >= 3 and is_word(x, words)]
            if len(real) < 3:
                out += sa
                continue
        # Pass A alone has specks: drop them (logged).
        if ra and not rb and all(SPECK_RE.match(x) for x in ra.split()):
            fixes.append(("collate:speck", ra, ""))
            out += [x for x in sa if x == "\n"]
            continue
        # Same words, differing only in stray punctuation at the edges: pass A
        # (read from the unprocessed image) stands.
        wa = [x for x in ra.split() if core(x)]
        wb = [x for x in rb.split() if core(x)]
        if len(wa) == len(wb) and all(core(x) == core(y) and core(x) for x, y in zip(wa, wb)):
            out += sa
            continue
        a_ok = all(is_word(t, words) for t in sa) and bool(ra) and bool(rb)
        b_ok = all(is_word(t, words) for t in sb) and bool(rb)
        if a_ok and not b_ok:
            out += sa
            continue  # A kept; nothing changed, nothing to log
        if b_ok and not a_ok:
            fixes.append(("collate:dictionary", ra, rb))
            # keep A's line breaks around B's words
            nl_after = sa and sa[-1] == "\n"
            out += [t for t in sb if t != "\n"]
            if nl_after:
                out.append("\n")
            continue
        disputes.append((ra, rb))
        out.append(f"[[DISPUTE:{len(disputes) - 1}]]")
        if sa and sa[-1] == "\n":
            out.append("\n")
    # Long s read as f: "cuftom" is not a word but "custom" is. Only when
    # the f-spelling is not a word, so real f-words are never touched.
    # Off unless the title's config says the copy-text uses the long s.
    for k, tok in enumerate(out if long_s else []):
        c = core(tok)
        if tok.endswith("-"):
            continue  # a line-end fragment is not a word yet
        if "f" in c and not is_word(c, words):
            for pos in [m.start() for m in re.finditer("f", c)]:
                cand = c[:pos] + "s" + c[pos + 1:]
                if is_word(cand, words):
                    new = tok.replace(c, cand, 1)
                    fixes.append(("collate:long-s", tok, new))
                    out[k] = new
                    break
    return out, fixes, disputes


def detok(toks: list[str]) -> str:
    s = ""
    for t in toks:
        if t == "\n":
            s = s.rstrip(" ") + "\n"
        else:
            s += t + " "
    return "\n".join(line.rstrip() for line in s.splitlines()) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    args = ap.parse_args()

    t = load_title(args.title)
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    log = ChangeLog(t)
    existing = read_disputes(t)
    next_id = 1 + max((int(d["id"][1:]) for d in existing), default=0)
    a_dir, b_dir = t.work / "ocr" / "A", t.work / "ocr" / "B"
    out_dir = t.work / "collated"
    out_dir.mkdir(parents=True, exist_ok=True)

    new_disputes = []
    n_fix = 0
    first = t.cfg.get("structure", {}).get("first_scan_page", 1)
    for pa in sorted(a_dir.glob("p*.txt")):
        idx = int(pa.stem[1:])
        if idx < first:
            continue  # front matter left out of the edition
        page = t.source_page(idx)
        pb = b_dir / pa.name
        toks, fixes, disps = collate_page(pa.read_text(encoding="utf-8"), pb.read_text(encoding="utf-8"), words,
                                              long_s=t.cfg.get("ocr", {}).get("long_s", False))
        for rule, before, after in fixes:
            log.add("collate", page, rule, before, after, who="collate")
            n_fix += 1
        ids = []
        for ra, rb in disps:
            did = f"D{next_id:04d}"
            next_id += 1
            ids.append(did)
            new_disputes.append({"id": did, "page": str(page), "A": ra, "B": rb, "proposal": "", "status": "open", "resolution": ""})
        text = detok(toks)
        text = re.sub(r"\[\[DISPUTE:(\d+)\]\]", lambda m: f"[[{ids[int(m.group(1))]}]]", text)
        (out_dir / pa.name).write_text(text, encoding="utf-8")
    write_disputes(t, existing + new_disputes)
    print(f"collated {len(list(a_dir.glob('p*.txt')))} pages: {n_fix} confident fixes logged, {len(new_disputes)} disputes")


if __name__ == "__main__":
    main()
