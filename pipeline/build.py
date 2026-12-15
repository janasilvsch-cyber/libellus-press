"""Stage 7, Build: print PDF, EPUB and sample PDF from master.md.

    python pipeline/build.py titles/LIB-012-kybalion            # draft build
    python pipeline/build.py titles/LIB-012-kybalion --release  # refuses unless ready

Everything comes from the one master file through one house template, so the
print book and the ebook can never disagree.

A release build refuses to run while any chapter in chapters.toml lacks
Jack's sign-off, or while any disputed reading is still open.

Writes build/<code>.pdf, build/<code>.epub, build/<code>-sample.pdf
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import typst

sys.path.insert(0, str(Path(__file__).parent))
from common import DISPUTE_RE, PAGE_RE, REPO, load_title, read_disputes  # noqa: E402


NP_RE = re.compile(r"\[np\. ([^\]]+)\]")


def typ_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def to_typst_markdown(md: str, disputes: dict[str, dict]) -> str:
    """Swap our markers for raw Typst calls that Pandoc passes through."""
    md = PAGE_RE.sub(lambda m: f"`#pg({typ_str(m.group(1))})`{{=typst}}", md)
    md = NP_RE.sub(lambda m: f"`#pg({typ_str(m.group(1))})`{{=typst}}", md)  # page break inside a footnote

    def disp(m: re.Match) -> str:
        d = disputes.get(m.group(1), {})
        if d.get("status") == "resolved":
            return d.get("resolution", "")
        return f"`#dispute({typ_str(m.group(1))}, {typ_str(d.get('A', '?'))})`{{=typst}}"

    return DISPUTE_RE.sub(disp, md)


def to_epub_markdown(md: str, disputes: dict[str, dict]) -> str:
    md = PAGE_RE.sub(lambda m: f'<span class="pg">[{m.group(1)}]</span>', md)
    md = NP_RE.sub(lambda m: f'<span class="pg">[{m.group(1)}]</span>', md)
    return DISPUTE_RE.sub(lambda m: disputes.get(m.group(1), {}).get("resolution") or disputes.get(m.group(1), {}).get("A", ""), md)


def pandoc(md: str, to: str, out: Path | None = None, extra: list[str] | None = None) -> str:
    cmd = ["pandoc", "-f", "markdown-smart", "-t", to] + (extra or [])
    if out:
        cmd += ["-o", str(out)]
    r = subprocess.run(cmd, input=md, capture_output=True, text=True, check=True)
    return r.stdout


def compile_pdf(body_typ: str, meta: dict, draft: bool, out: Path) -> None:
    template = (REPO / "template" / "libellus.typ").resolve()
    with tempfile.TemporaryDirectory(dir=REPO) as tmp:
        tmpd = Path(tmp)
        main = (
            f'#import "{Path("..") / template.relative_to(REPO)}": *\n'
            f"#show: libellus.with(title: {typ_str(meta['short_title'])}, author: {typ_str(meta['author'])}, draft: {'true' if draft else 'false'}, "
            f"chapter-label: {typ_str(meta.get('chapter_label', 'Chapter'))})\n\n"
            + body_typ
        )
        (tmpd / "main.typ").write_text(main, encoding="utf-8")
        typst.compile(str(tmpd / "main.typ"), output=str(out), root=str(REPO))


def check_release(t) -> list[str]:
    problems = []
    with open(t.dir / "chapters.toml", "rb") as f:
        chapters = tomllib.load(f).get("chapter", [])
    for c in chapters:
        if c.get("status") != "Signed off" or not c.get("signed_off"):
            problems.append(f"chapter {c['number']} ({c['title']}) is not signed off")
    open_d = [d["id"] for d in read_disputes(t) if d["status"] != "resolved"]
    if open_d:
        problems.append(f"{len(open_d)} disputed readings still open: {', '.join(open_d[:10])}")
    if t.cfg.get("test_title"):
        problems.append("this is a test title (test_title = true) and is never released")
    return problems


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title")
    ap.add_argument("--release", action="store_true")
    args = ap.parse_args()

    t = load_title(args.title)
    if args.release:
        problems = check_release(t)
        if problems:
            sys.exit("Release refused:\n  - " + "\n  - ".join(problems))
    disputes = {d["id"]: d for d in read_disputes(t)}
    md = t.master.read_text(encoding="utf-8")
    meta = t.cfg["meta"]
    code = t.code

    body = pandoc(to_typst_markdown(md, disputes), "typst")
    compile_pdf(body, meta, not args.release, t.build / f"{code}.pdf")

    # Sample: everything up to the start of the second chapter.
    heads = [m.start() for m in re.finditer(r"(?m)^# ", md)]
    sample_md = md[: heads[1]] if len(heads) > 1 else md
    compile_pdf(pandoc(to_typst_markdown(sample_md, disputes), "typst"), meta, not args.release, t.build / f"{code}-sample.pdf")

    css = REPO / "template" / "epub.css"
    pandoc(
        to_epub_markdown(md, disputes), "epub3", t.build / f"{code}.epub",
        ["--metadata", f"title={meta['short_title']}", "--metadata", f"author={meta['author']}",
         "--metadata", "publisher=Libellus", "--css", str(css), "--split-level=1"],
    )
    print(f"built {code}: pdf, sample pdf, epub -> {t.build}")


if __name__ == "__main__":
    main()
