---
name: chapter-review
description: Send a chapter of a Libellus title to Jack for reading (side-by-side review PDF, Notion Chapters status) and bring his Acrobat markup back into master.md with sync.py. Use when asked to prepare a chapter for review, when Jack sends back a marked-up review PDF or .zip, or to explain how to mark up a review PDF.
argument-hint: "<title> <chapter number> [marked-up PDF]"
---

# Chapter review round trip

Arguments: `$ARGUMENTS`. Apply the `press-rules` skill first.

## Out: prepare a chapter for Jack

1. Check the chapter's open disputes have AI proposals (run the `resolve-disputes`
   skill on that chapter first if not).
2. `python3 pipeline/review.py <title> --chapter N` (N is the `order` in
   `chapters.toml`, so 1 is the Introduction if there is one). This writes
   `review/chNN-review.pdf` and sets the chapter to `Ready to read`.
3. Set the Notion Chapters row's status to match. Commit `chapters.toml`.
4. Give Jack the PDF (attach it, or put it in the project files) with the
   markup rules below, in a few lines.

## How Jack marks it up (tell him this, briefly)

Left page: the scan. Right page: our text. Yellow = a correction the pipeline
made. Red = a disputed reading; A, B and the AI proposal are in the notes column.

- **Dispute:** a comment on or beside the red text saying `A`, `B`, or the right reading.
- **Correction:** strike through the words and type the replacement in the
  comment; an empty comment deletes them.
- **Quick fix:** a comment reading `old words -> new words`.
- Anything else is passed along as a note.
- Save the PDF and send it back as a **.zip** (a bare PDF upload gets turned into
  text by the chat app).

## Back: sync Jack's markup

1. Unzip, and check it is the review PDF for the expected chapter (title page and
   page range).
2. `python3 pipeline/sync.py <title> <marked.pdf> --dry-run` and read the report.
3. If it looks right, run it without `--dry-run`. Every applied change is written
   to `master.md` and logged in `changes.log` with `who = Jack`.
4. Read `review/chNN-sync-report.md`. Anything **not applied** (words not found
   exactly once on that page) must go back to Jack as a short list with page
   numbers and his comment text. Never guess where he meant.
5. Notes that are not text changes (queries, ideas for the introduction) go to
   Jack as a list, or to `apparatus/` notes if he asked for that.
6. Commit `master.md`, `changes.log`, `disputes.md`, `chapters.toml` with the
   counts in the message.
7. Sign-off stays with Jack: he signs the chapter off in Notion. Only then copy
   `Signed off` and the date into `chapters.toml`.

Sync has been tested with PyMuPDF-made annotations; real Acrobat annotations may
use other types (ink, sticky notes away from the text). If any are skipped,
list them for Jack and propose a script fix rather than hand-applying them.
