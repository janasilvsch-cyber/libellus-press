"""Table of emendations: every place the edition's wording departs from the copy-text on purpose.

    python pipeline/emendations.py titles/LIB-012-kybalion

Reads changes.log rows with rule jack:emendation (written by sync.py --emend)
and writes apparatus/emendations.md: page of the copy-text, what it printed,
and what this edition prints. Corrections of misprints and OCR errors are not
emendations and are not listed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ChangeLog, load_title  # noqa: E402


def page_key(p: str):
    return (0, int(p)) if p.isdigit() else (1, p)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    args = ap.parse_args()
    t = load_title(args.title)
    rows = [r for r in ChangeLog.read(t.changes) if r["rule"] == "jack:emendation"]
    year = t.cfg.get("meta", {}).get("copy_text_year", "Copy-text")
    out = ["# Emendations\n\n",
           f"Places where this edition's wording departs on purpose from the {year} text. ",
           "Corrected misprints are not listed.\n\n",
           f"| Page | {year} reads | This edition reads | Change |\n| --- | --- | --- | --- |\n"]
    for r in sorted(rows, key=lambda r: (page_key(r["page"]), r["id"])):
        before, after = r["before"], r["after"]
        if "|" in before:  # an insertion: show it in the words around it
            left, right = (s.strip() for s in before.split("|", 1))
            # The context was cut at a fixed length: drop the partial word at each end.
            left = left.split(" ", 1)[1] if len(left.split()) > 2 else left
            right = right.rsplit(" ", 1)[0] if len(right.split()) > 2 else right
            before = f"{left} {right}"
            after = f"{left} {after.strip()} {right}"
        cell = lambda s: s.replace("|", "\\|").replace("\n", " ").strip() or "(nothing)"
        out.append(f"| {r['page']} | {cell(before)} | {cell(after)} | {r['id']} |\n")
    dest = t.dir / "apparatus" / "emendations.md"
    dest.write_text("".join(out), encoding="utf-8")
    print(f"{len(rows)} emendations -> {dest}")


if __name__ == "__main__":
    main()
