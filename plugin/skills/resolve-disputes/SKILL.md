---
name: resolve-disputes
description: The AI vision pass of the Libellus pipeline. Read the scan page image for each open disputed reading in a title's disputes.md and write a proposed reading into the AI proposal column, without closing any dispute. Use after collate or witness, or when asked to propose readings for disputes.
argument-hint: "<title folder or code> [chapter N | pages A-B]"
---

# Propose readings for open disputes

Arguments: `$ARGUMENTS`. Apply the `press-rules` skill first.

Jack decides every disputed reading. Your job is to give him the best third
opinion, read from the actual page image, so his decision on the review PDF is
quick. **You never mark a dispute resolved, and you never edit `master.md` here.**

## Steps

1. Read `disputes.md`. Take the rows with status `open` (limit to the chapter or
   pages asked for; chapter page ranges are in `chapters.toml`). Skip rows that
   already have a proposal unless asked to redo them.
2. For each row, find the page image. The `page` column is the printed page of
   the source edition, so the scan page is `page + page_offset` (from
   `title.toml`), and the image is `work/pages/p{scan:04d}.png`. If `work/pages/`
   is missing, render just the pages you need:
   `python3 pipeline/ocr.py <title> --pages <scan pages>`.
3. Look at the image (crop and zoom around the line if needed: find it from the
   `[[Dnnnn]]` marker's context in `master.md`). Read what is printed.
4. Write the proposal into the AI proposal cell: the reading exactly as printed,
   then a short reason in parentheses when it is not obvious, e.g.
   `The (small capitals THE; chapter title)` or `cometh (archaic form, as printed)`.
   If you cannot read it with confidence, write `? (gutter clipped)` or similar
   rather than guess.
5. Change only the AI proposal cell of each row, and keep every other cell
   byte-for-byte. Never put a `|` in a proposal (write "vertical bar"). Rows whose
   readings already contain `\|` are split wrongly by `read_disputes()` in
   `pipeline/common.py`, so don't round-trip the whole file through
   `read_disputes`/`write_disputes` while any such row exists: edit those lines
   directly, and check the row count is unchanged afterwards.
6. Report: how many proposals written, how many uncertain, and any pattern worth a
   script fix (for example a ligature Tesseract always misreads, which belongs in
   `clean.py` or `extra_words`).
7. Commit `disputes.md` with a message such as
   `LIB-012: AI proposals for 37 disputes in chapters I-III`.

## Reading the scan faithfully

- Propose what the copy-text prints, including its spelling, capitals, italics
  and punctuation. Modernising is not allowed; obvious printer's errors are
  flagged in the reason, not corrected.
- Small capitals, ligatures and long s: give the plain reading and name the
  feature in the reason.
- Known trap in the 1908 Kybalion scan: the BYU copy clips the gutter on some
  right-hand pages (seen on 133, 135, 141), so letters are lost in every OCR.
  Say so in the reason.
