"""Stage 3b, Structure: assemble the cleaned pages into master.md.

    python pipeline/structure.py titles/LIB-T01-kybalion [--force]

master.md is the one source of truth for the edition. Once it exists, all
further changes go through the logged steps (sync.py, or a logged edit), so
this script refuses to overwrite it without --force.

What it does:
  * puts a source-page marker [p. 47] where each page of the copy-text begins
  * carries a paragraph across a page break when it plainly continues
  * rejoins a word hyphenated across a page break (logged)
  * turns "CHAPTER I" + a short title line into "# I · Title"
  * writes chapters.toml: one entry per chapter with its source pages

Footnotes, verse and tables are not handled yet (the Kybalion test text has
none worth the effort); they are the next things to add.
"""
from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from collate import load_words  # noqa: E402
from common import PAGE_RE, ChangeLog, load_title  # noqa: E402

SMALL = set("a an and as at but by for in nor of on or the to with".split())


def title_case(s: str) -> str:
    out = []
    for k, w in enumerate(s.lower().split()):
        out.append(w if k and w in SMALL else w[:1].upper() + w[1:])
    return " ".join(out)


END_PUNCT = re.compile(r"[.!?:”\"’')\]]$")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--force", action="store_true", help="overwrite an existing master.md")
    args = ap.parse_args()

    t = load_title(args.title)
    if t.master.exists() and not args.force:
        sys.exit(f"{t.master} exists; it is the source of truth. Use --force only to rebuild a test title.")
    scfg = t.cfg.get("structure", {})
    chap_re = re.compile(scfg.get("chapter_re", r"^CHAPTER [IVXLC]+\.?$"))
    first_page = scfg.get("first_scan_page", 1)
    words = load_words(t.cfg.get("ocr", {}).get("extra_words", []))
    log = ChangeLog(t)

    paras: list[str] = []  # each item is a paragraph; markers live inline
    for p in sorted((t.work / "clean").glob("p*.txt")):
        idx = int(p.stem[1:])
        if idx < first_page:
            continue
        page = t.source_page(idx)
        marker = f"[p. {page}]"
        page_paras = [s for s in p.read_text(encoding="utf-8").split("\n\n") if s.strip()]
        if not page_paras:
            continue
        head = page_paras[0].strip()
        if paras and not chap_re.match(head):
            prev = paras[-1]
            m = re.search(r"(\w+)-$", prev)
            if m:
                first = re.match(r"([\w’']+)(.*)$", head, re.S)
                if first:
                    joined = m.group(1) + first.group(1)
                    keep = joined.lower() not in words and f"{m.group(1)}-{first.group(1)}".lower() in words
                    merged = f"{m.group(1)}-{first.group(1)}" if keep else joined
                    log.add("structure", page, "clean:hyphen-page", f"{m.group(1)}-|{first.group(1)}", merged)
                    # The page marker goes after the rejoined word.
                    paras[-1] = prev[: m.start(1)] + merged + " " + marker + first.group(2)
                    paras += page_paras[1:]
                    continue
            if not END_PUNCT.search(prev) or head[:1].islower():
                paras[-1] = prev + " " + marker + " " + head
                paras += page_paras[1:]
                continue
        page_paras[0] = marker + " " + head
        paras += page_paras

    # Headings and chapter table.
    out: list[str] = []
    chapters: list[dict] = []
    i = 0
    current_page = None
    pending = ""
    while i < len(paras):
        para = paras[i]
        pages_here = PAGE_RE.findall(para)
        bare = PAGE_RE.sub("", para).strip()
        if chap_re.match(bare):
            num = re.sub(r"(?i)^chapter\s+", "", bare).rstrip(".")
            title_txt = ""
            if i + 1 < len(paras):
                nxt = PAGE_RE.sub("", paras[i + 1]).strip()
                if len(nxt) < 80 and not nxt.endswith("."):
                    title_txt = title_case(nxt) if nxt.isupper() else nxt
                    i += 1
            start = pages_here[0] if pages_here else current_page
            out.append(f"# {num} · {title_txt}".rstrip(" ·"))
            if pages_here:
                pending = f"[p. {pages_here[0]}] "
            if chapters:
                chapters[-1]["last_page"] = str(current_page)
            chapters.append({"order": len(chapters) + 1, "number": num, "title": title_txt, "first_page": str(start)})
        else:
            out.append(pending + para)
            pending = ""
        if pages_here:
            current_page = pages_here[-1]
        i += 1
    if chapters:
        chapters[-1]["last_page"] = str(current_page)

    t.master.write_text("\n\n".join(out) + "\n", encoding="utf-8")
    write_chapters(t, chapters)
    print(f"master.md: {len(out)} blocks, {len(chapters)} chapters")


def write_chapters(t, chapters: list[dict]) -> None:
    """chapters.toml keeps per-chapter state. Status mirrors Notion's Chapters database."""
    old = {}
    path = t.dir / "chapters.toml"
    if path.exists():
        with open(path, "rb") as f:
            old = {c["order"]: c for c in tomllib.load(f).get("chapter", [])}
    lines = ["# One entry per chapter. status and signed_off mirror the Chapters database in Notion.\n",
             "# signed_off is set only after Jack signs the chapter off there.\n"]
    for c in chapters:
        prev = old.get(c["order"], {})
        lines += [
            "\n[[chapter]]\n",
            f"order = {c['order']}\n",
            f"number = \"{c['number']}\"\n",
            f"title = \"{c['title']}\"\n",
            f"first_page = \"{c['first_page']}\"\n",
            f"last_page = \"{c['last_page']}\"\n",
            f"status = \"{prev.get('status', 'Processing')}\"\n",
            f"signed_off = \"{prev.get('signed_off', '')}\"\n",
        ]
    path.write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
