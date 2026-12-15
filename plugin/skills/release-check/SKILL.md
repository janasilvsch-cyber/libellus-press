---
name: release-check
description: Check whether a Libellus title is ready to release, against the release, proofing and launch checklists, the repo state and Notion, and list exactly what is still missing. Read-only. Use when asked whether a book can ship, what is left on a title, or before a release build.
argument-hint: "<title folder or code>"
---

# Release readiness

Arguments: `$ARGUMENTS`. Apply the `press-rules` skill first. This skill only
reads and reports; it changes nothing and publishes nothing.

## Check each item and mark it done, missing, or unknown

From `checklists/release.md`:

- Rights card approved: Notion Titles row, Rights = "Approved by Jack". Also
  `test_title` is not `true` in `title.toml`.
- Every chapter signed off: every `[[chapter]]` in `chapters.toml` has
  `status = "Signed off"` and a `signed_off` date, and Notion Chapters agrees.
- Zero open disputes: no `| open |` rows in `disputes.md` and no `[[D` markers in
  `master.md`.
- Human proofreader's pass done, if the title is over the proofreading threshold.
- Printed proofs checked from both printers (IngramSpark, KDP).
- Ebook built from the same master as print (one `build.py` run, same commit).
- ISBNs assigned; legal deposit to Library and Archives Canada scheduled.

From `checklists/proofing.md`: AI typo and consistency pass done (flagged on a
review PDF, never auto-fixed), Jack's read of a printed proof, and the proof
items (running heads, margin page numbers, chapter openings, widows and orphans,
transliteration, glossary and index page numbers).

From `checklists/launch.md` if it exists: list the dated items still open against
the planned release date in Titles.

Apparatus: `apparatus/` has the introduction (Jack's) and the notes, glossary and
bibliography the edition promises.

Then, as a dry run, `python3 pipeline/build.py <title> --release` and quote what
it refuses on, if anything. If it builds, say so and remove nothing.

## Report

A short table: item, state, evidence (file and line, or Notion link). Then one
line: "Ready" or "Not ready: N items", and the next item Jack has to do himself.
Never tick an item that needs Jack's sign-off or a purchase on his behalf.
