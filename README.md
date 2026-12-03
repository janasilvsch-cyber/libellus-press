# libellus-press

The text pipeline for Libellus editions. It's built from scripts the press owns, and every
change to a text is logged against the source scan. See the Project Kit (section 5) for the why.

## Layout

```
pipeline/      ocr, collate, clean, structure, review, sync, build (+ common.py, data/words.txt)
template/      Typst house template (libellus.typ) and ebook CSS
titles/        one folder per title, e.g. LIB-012-kybalion/
  title.toml     scan path, page offset, running heads, extra words
  master.md      the edited text: the one source of truth
  changes.log    every change: id, when, stage, page, rule, before, after, who
  disputes.md    readings awaiting Jack
  chapters.toml  per-chapter status, mirrored from Notion's Chapters database
  apparatus/     introduction, notes, glossary, bibliography
checklists/    release, proofing, rights
tests/         synthetic fixture + end-to-end test (tests/run_fixture.sh)
```

Scans stay out of the repo. They go in `Libellus Publishing/scans/<code>/` on Jack's computer.
`work/`, `review/` and `build/` inside a title are generated and not committed.

## Running a title

```
python3 pipeline/ocr.py       titles/LIB-012-kybalion   # 1 ingest: two OCR passes per page
python3 pipeline/collate.py   titles/LIB-012-kybalion   # 2 collate: confident fixes logged, rest -> disputes.md
#   (a Claude session reads the page images and adds AI proposals to disputes.md)
python3 pipeline/clean.py     titles/LIB-012-kybalion   # 3 silent fixes from the edition standard, all logged
python3 pipeline/structure.py titles/LIB-012-kybalion   #   -> master.md with [p. N] markers, chapters.toml
python3 pipeline/witness.py   titles/LIB-012-kybalion ia-ocr.txt   #   third OCR (another engine) fixes non-words, hints at disputes
python3 pipeline/quotes.py    titles/LIB-012-kybalion   #   house style: “ ” quotes, closed-up em dashes, all logged
python3 pipeline/review.py    titles/LIB-012-kybalion --chapter 1   # 4 side-by-side review PDF
#   5 Jack reads and annotates in Acrobat, then signs off in Notion
python3 pipeline/sync.py      titles/LIB-012-kybalion path/to/ch01-review.pdf   # 6 annotations -> master
python3 pipeline/build.py     titles/LIB-012-kybalion [--release]               # 7 print PDF, EPUB, sample
```

`--release` refuses while any chapter lacks sign-off, any dispute is open, or the title is a test title.

## Marking up a review PDF

Left: the scan. Right: our text of the same page. Yellow marks a correction the pipeline made, and
red marks a disputed reading. Both are explained in the notes column.

* **Dispute:** add a comment on or beside the red text that says `A`, `B` or the right reading.
* **Correction:** strike through the words and type the replacement in the comment. Leave the comment empty to delete the words.
* **Quick fix:** a comment reading `old words -> new words`.
* Anything else is passed along as a note. Nothing is guessed: if the marked words can't be found
  exactly once on that page, the change is listed in the sync report as not applied.

## Setup

Python 3.11+, `tesseract-ocr`, `pandoc` 3.1+, then `pip install -r requirements.txt`.
Test with `bash tests/run_fixture.sh`.

## Known gaps (prototype)

* Footnotes, verse and tables aren't structured yet.
* The second OCR pass is Tesseract on a binarised image, not a second engine. The AI vision pass runs in a Claude session on disputed readings only.
* Margin page numbers sit slightly below their line. The typeface (Libertinus Serif) is a placeholder until the house design is decided.
* Sync is tested with annotations made by PyMuPDF. It still needs testing with real Acrobat annotations.
