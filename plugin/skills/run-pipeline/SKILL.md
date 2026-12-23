---
name: run-pipeline
description: Run one or more stages of the libellus-press text pipeline (ocr, collate, clean, structure, witness, quotes, case, review, sync, build) on a title, check the result, and report. Use when asked to OCR a scan, rebuild master.md, make a review PDF, sync Jack's markup, or build the print PDF and EPUB.
argument-hint: "<title folder or code> [stage ...]"
---

# Run the Libellus pipeline

Arguments: `$ARGUMENTS` (a title folder like `titles/LIB-012-kybalion` or just a
code like `LIB-012`, then optional stage names). With no stage, ask nothing:
report where the title stands (see "Where is it?") and propose the next stage.

First apply the `press-rules` skill. In particular: confirm the title's rights card
is approved (or that it is a `LIB-Txx` test title) before any stage that edits text.

Run from the root of the `libellus-press` repo. If you are elsewhere, find it
(`git rev-parse --show-toplevel`, or the folder holding `pipeline/` and `titles/`).

## Stages

| # | Stage | Command | Writes |
| --- | --- | --- | --- |
| 1 | ingest | `python3 pipeline/ocr.py <title> [--pages 1-40] [--scan PATH]` | `work/ocr/A`, `work/ocr/B` (two Tesseract passes). With `[ocr] layout = "text-layer"` in title.toml, each page is split into body and footnotes (`pipeline/layout.py`, from the scan's own text layer), and the text layer is kept as pass C to break A/B ties |
| 2 | collate | `python3 pipeline/collate.py <title>` | `work/collated/`, confident fixes to `changes.log`, the rest to `disputes.md` |
| 2b | AI proposals | the `resolve-disputes` skill | AI proposal column of `disputes.md` |
| 3a | clean | `python3 pipeline/clean.py <title>` | `work/clean/`, silent fixes allowed by the edition standard, all logged |
| 3b | structure | `python3 pipeline/structure.py <title> [--force]` | `master.md` with `[p. N]` markers, `chapters.toml` |
| 3b′ | drop capitals | `python3 pipeline/dropcaps.py <title> <witness.txt> [--dry-run]` | restores the big initial letter OCR loses after a heading, confirmed by the witness |
| 3c | witness | `python3 pipeline/witness.py <title> <other-ocr.txt> [--from-chapter N] [--dry-run] [--report F] [--anchor --drop REGEX --label NAME] [--proposals-only]` | third-witness fixes of non-words, hints into disputes. `--anchor` finds each chapter in a witness laid out differently (an e-text); `--proposals-only` only writes hints |
| 3e | hand fixes | `python3 pipeline/fix.py <title> --page N --old … --new … --why …` or `--batch fixes.tsv` | logged corrections read from the page image (lost headings, footnotes whose mark OCR missed, catchwords). Never closes a dispute |
| 3d | quotes | `python3 pipeline/quotes.py <title> [--from-chapter N] [--dry-run]` | curly double quotes, closed em dashes, logged; book titles in title.toml `[quotes] book_titles` set in italics, and a source line after a quotation as `”—*Title*` (CMOS epigraph style) |
| 3f | case | `python3 pipeline/case.py <title> --dry-run --report caps.md`, then without `--dry-run` | **default for every title.** Modern capitals: lower-cases mid-sentence capitals on common words (house:case), converts words in capitals (house:caps; THE ALL -> the All) and sets capitals used for emphasis in italics (house:emphasis). Names kept for every title: `pipeline/data/case-keep.txt`; this book's own names go in title.toml `[case] keep`. Read the report first and add the book's names (characters, places, spellings like Asclepios) before the real run. Re-run after every sync: it only touches what is left |
| 4 | review | `python3 pipeline/review.py <title> --chapter N` or `--all` | `review/chNN-review.pdf` |
| 5 | Jack reads | (Jack, in Acrobat; signs off in Notion) | |
| 6 | sync | `python3 pipeline/sync.py <title> <marked.pdf> [--dry-run]` | `master.md`, `changes.log`, `review/chNN-sync-report.md` |
| 7 | build | `python3 pipeline/build.py <title> [--release]` | `build/<code>.pdf`, `.epub`, `-sample.pdf` |

`witness.py` and `quotes.py` exist once the Kybalion branch is merged; check
`ls pipeline/` and skip them if absent.

## Guard rails

- `structure.py` refuses to overwrite `master.md`. Use `--force` only when Jack
  asks to rebuild from the scan, and say that every later logged change (synced
  markup, witness, quotes) will have to be re-run.
- Before `witness.py` or `quotes.py`, never touch a chapter Jack is currently
  marking up: pass `--from-chapter` past it, so his marks still match the text.
- Prefer `--dry-run` first for `sync.py`, `witness.py` and `quotes.py`, show the
  counts, then run for real.
- `build.py --release` must refuse for a test title, an unsigned chapter or an
  open dispute. Never work around that check; report what blocks it.
- Scans are on Jack's computer (`Libellus Publishing/scans/<code>/`). In a cloud
  session, look for a copy in the project files (`scans/<code>/`) or ask for the
  scan. Never commit a scan.

## After each stage

1. Show what changed: new rows in `changes.log` (`tail`, count by `rule`), new or
   resolved rows in `disputes.md`, chapter statuses in `chapters.toml`.
2. Spot-check a few changes against the page image when the stage edited text.
3. If `chapters.toml` statuses changed, update the matching Notion Chapters rows.
4. Commit the title's tracked files (`master.md`, `changes.log`, `disputes.md`,
   `chapters.toml`, `title.toml`) with a message naming the stage and counts.
   Generated `work/`, `review/`, `build/` stay out of git.

## Where is it?

To report a title's state: `grep -c '| open |' disputes.md`, the status of each
chapter in `chapters.toml`, `wc -l changes.log`, whether `master.md` and `build/`
exist, and the Notion Titles row's Stage and Rights. Then name the next stage.

## Self-test

After changing any script in `pipeline/`, run `bash tests/run_fixture.sh`. It must
end with `fixture test passed`.
