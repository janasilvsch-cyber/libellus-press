---
name: new-title
description: Set up a new Libellus title in the libellus-press repo (titles/<code>-<slug>/ with title.toml, empty logs and apparatus) once Jack has approved its rights card, and tune title.toml against the scan. Use when Jack approves a title and asks to start work on it.
argument-hint: "<code> <slug> [scan path]"
---

# Start a new title

Arguments: `$ARGUMENTS`. Apply the `press-rules` skill first.

1. **Rights gate.** Open the Notion Titles row. Rights must be "Approved by Jack".
   If not, stop and offer the `rights-check` skill instead. (A `LIB-Txx` test
   title needs no rights card, but set `test_title = true`.)
2. **Code.** Use the catalogue code on the Titles row. If it has none, propose the
   next free `LIB-0xx` and let Jack confirm; never reuse a code.
3. **Folder.** Create `titles/<code>-<slug>/` with:
   - `title.toml` (copy the layout in the `press-rules` reference
     `title-files.md`; set `code`, `test_title`, `[meta]`, and `[source] scan`
     pointing to `~/Libellus Publishing/scans/<code>/<file>.pdf`),
   - `apparatus/.gitkeep`.
   Do not create `master.md`, `changes.log`, `disputes.md` or `chapters.toml`;
   the pipeline makes them.
4. **Tune against the scan.** OCR a sample first:
   `python3 pipeline/ocr.py <title> --pages 1-30`. From the page images set
   `page_offset` (scan page minus printed page), `first_scan_page` (first page of
   the text proper), `running_heads` regexes, `chapter_re`, and `extra_words` for
   the terms of art in this book. Note any hard pages (Greek, Hebrew, diagrams,
   clipped gutters).
   Add a `[case]` section for modern capitalization (pipeline/case.py runs on
   every title): `keep` lists this book's own names not already in
   `pipeline/data/case-keep.txt`; `keep_phrases` and `caps_map` only if needed.
   Fill `keep` from `case.py --dry-run --report` once master.md exists.
5. **Notion.** Set the Titles row's repo folder / Stage if those fields exist.
   Chapters rows get created after `structure.py` produces `chapters.toml`.
6. Commit on a branch and open a PR named `<code>: set up <short title>`.
   Then continue with the `run-pipeline` skill from stage 1.
