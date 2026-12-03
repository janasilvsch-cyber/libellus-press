---
name: press-rules
description: Standing rules and conventions of Libellus Publishing (Jack's small press of Hermetic and esoteric public-domain editions). Load before any Libellus work, such as editing a title's text, running the libellus-press pipeline, catalogue codes (LIB-0xx), title.toml, rights cards, the Notion Titles/Chapters/Prospects databases, or marketing reports.
---

# Libellus press rules

Libellus Publishing reissues out-of-print and overpriced Hermetic and esoteric
public-domain texts as "Libellus editions". Jack is the publisher and the only
person who approves anything. These rules come from the Project Kit (section 1)
and override convenience every time.

## Standing rules

1. **No editorial work on a title without a rights card Jack approved.** In Notion
   Titles, `Rights` must read *Approved by Jack* before you touch its text. Use the
   `rights-check` skill to draft a card; never approve one yourself.
2. **Every change to a text is a logged, reviewable diff against the source scan.**
   Change `master.md` only through the pipeline scripts (which append to
   `changes.log`) or by appending your own row to `changes.log` for every manual
   edit, with `who = claude`. Never rewrite silently, never "tidy" the text.
3. **A book ships only when Jack has signed off every chapter**, read beside the
   original scan. You never set `signed_off` in `chapters.toml` or Notion.
4. **Jack writes the introductions.** You may research and draft notes, glossary
   and bibliography in `apparatus/`, each claim with a source you actually opened.
5. **Never spend money, send outreach, publish, list, or create accounts** without
   Jack's explicit yes in the conversation. Draft emails; never send them.
6. **Keep the brand separate from Jack's identity** in anything public.
7. **Prefer owned, deterministic tools** (the scripts in `pipeline/`) over asking a
   model to redo work each time. If a fix will recur, add it to a script.
8. Keep messages to Jack short. Lead with what he needs to decide or do.

## Conventions

- **Catalogue codes:** `LIB-001`, `LIB-002`, ... for real editions, assigned in
  Notion Titles when Jack approves a title. `LIB-T01`-style codes are test titles
  (never sold; `test_title = true` in `title.toml`). Check Notion for the next free
  number; never reuse one.
- **Title folder:** `titles/<code>-<slug>/`, e.g. `titles/LIB-012-kybalion/`. See
  [references/title-files.md](references/title-files.md) for every file in it.
- **Scans are never committed.** They live on Jack's computer in
  `Libellus Publishing/scans/<code>/` and are pointed to from `title.toml`.
  `work/`, `review/` and `build/` inside a title are generated and git-ignored.
- **Review PDFs** are annotated by Jack in Adobe Acrobat on his laptop. Uploads of
  PDFs into Claude chat get converted to text, so ask him for a `.zip`.
- Tools: Python 3.11+, `tesseract-ocr`, `pandoc` 3.1+, Typst, `pip install -r
  requirements.txt`. Test the pipeline with `bash tests/run_fixture.sh`.

## Where things live

See [references/notion.md](references/notion.md) for the Notion databases
(Titles, Chapters, Prospects, Outreach log, Marketing reports) and the weekly
scheduled tasks. Repo checklists: `checklists/rights.md`, `proofing.md`,
`release.md` (and `launch.md` once merged).

## Related skills

`run-pipeline` (stages 1 to 7), `new-title`, `resolve-disputes` (AI vision pass),
`chapter-review` (review PDF out, Jack's markup back in), `rights-check`,
`release-check`.
