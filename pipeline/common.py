"""Shared helpers: title config, paths, and the change log.

Every change the pipeline makes to the text is appended to the title's
changes.log as one tab-separated row:

    id  when  stage  page  rule  before  after  who

Nothing is changed silently: a change that is not in the log did not happen.
"""
from __future__ import annotations

import csv
import datetime as _dt
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOG_FIELDS = ["id", "when", "stage", "page", "rule", "before", "after", "who"]


@dataclass
class Title:
    dir: Path
    cfg: dict

    @property
    def code(self) -> str:
        return self.cfg["code"]

    @property
    def work(self) -> Path:
        """Scratch output (page images, raw OCR). Never committed."""
        w = self.dir / "work"
        w.mkdir(exist_ok=True)
        return w

    @property
    def master(self) -> Path:
        return self.dir / "master.md"

    @property
    def changes(self) -> Path:
        return self.dir / "changes.log"

    @property
    def disputes(self) -> Path:
        return self.dir / "disputes.md"

    @property
    def build(self) -> Path:
        b = self.dir / "build"
        b.mkdir(exist_ok=True)
        return b

    def source_page(self, index: int) -> int | str:
        """Source-edition page number for scan page `index` (1-based)."""
        off = self.cfg.get("source", {}).get("page_offset", 0)
        n = index - off
        return n if n >= 1 else f"pre{index}"


def load_title(path: str | os.PathLike) -> Title:
    d = Path(path).resolve()
    with open(d / "title.toml", "rb") as f:
        cfg = tomllib.load(f)
    return Title(d, cfg)


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def _unesc(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"t": "\t", "n": "\n", "\\": "\\"}.get(m.group(1), m.group(1)), s)


class ChangeLog:
    """Append-only change log for one title."""

    def __init__(self, title: Title):
        self.path = title.changes
        self._next = self._last_id() + 1
        if not self.path.exists():
            self.path.write_text("\t".join(LOG_FIELDS) + "\n", encoding="utf-8")

    def _last_id(self) -> int:
        if not self.path.exists():
            return 0
        last = 0
        for row in self.read(self.path):
            try:
                last = max(last, int(row["id"][1:]))
            except (ValueError, KeyError):
                pass
        return last

    def add(self, stage: str, page, rule: str, before: str, after: str, who: str = "pipeline") -> str:
        cid = f"C{self._next:05d}"
        self._next += 1
        row = [cid, now(), stage, str(page), rule, _esc(before), _esc(after), who]
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("\t".join(row) + "\n")
        return cid

    @staticmethod
    def read(path: Path) -> list[dict]:
        if not path.exists():
            return []
        rows = []
        with open(path, encoding="utf-8") as f:
            reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            header = next(reader, None)
            for r in reader:
                if len(r) != len(LOG_FIELDS):
                    continue
                d = dict(zip(LOG_FIELDS, r))
                d["before"], d["after"] = _unesc(d["before"]), _unesc(d["after"])
                rows.append(d)
        return rows


# --- disputes.md -----------------------------------------------------------
# A Markdown table, one row per disputed reading. Status is "open" until Jack
# (or Claude, for an AI proposal Jack accepts) resolves it.

DISPUTE_HEADER = "| id | page | A | B | AI proposal | status | resolution |\n| --- | --- | --- | --- | --- | --- | --- |\n"


def read_disputes(title: Title) -> list[dict]:
    if not title.disputes.exists():
        return []
    rows = []
    for line in title.disputes.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| D"):
            continue
        # Cells are split on unescaped pipes; write_disputes escapes "|" inside a reading as "\\|".
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip()[1:-1])]
        if len(cells) < 7:
            continue
        rows.append(dict(zip(["id", "page", "A", "B", "proposal", "status", "resolution"], cells)))
    return rows


def write_disputes(title: Title, rows: list[dict]) -> None:
    def cell(s: str) -> str:
        return str(s).replace("|", "\\|")

    out = ["# Disputed readings\n\n", "Open readings wait for Jack. Answer them on the review PDF.\n\n", DISPUTE_HEADER]
    for r in rows:
        out.append("| " + " | ".join(cell(r.get(k, "")) for k in ["id", "page", "A", "B", "proposal", "status", "resolution"]) + " |\n")
    title.disputes.write_text("".join(out), encoding="utf-8")


DISPUTE_RE = re.compile(r"\[\[(D\d{4,})\]\]")
PAGE_RE = re.compile(r"\[p\. ([^\]]+)\]")
