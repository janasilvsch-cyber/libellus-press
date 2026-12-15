# Files in a title folder

`titles/<code>-<slug>/`

| File | What it is | Who changes it |
| --- | --- | --- |
| `title.toml` | Scan path, page offset, OCR extra words, running-head patterns, chapter regex | Set up once per title |
| `master.md` | The edited text with `[p. N]` page markers: the one source of truth | Pipeline scripts only, every change logged |
| `changes.log` | Tab-separated: `id when stage page rule before after who` | Appended by scripts; never edited or reordered |
| `disputes.md` | Table of readings awaiting Jack: `id page A B AI-proposal status resolution` | `collate.py` adds; AI proposals added by Claude; resolved only by `sync.py` from Jack's marks |
| `chapters.toml` | One `[[chapter]]` per chapter: order, number, title, first/last page, status, signed_off | Mirrors the Notion Chapters database; `signed_off` only after Jack signs off in Notion |
| `apparatus/` | Introduction (Jack's), notes, glossary, bibliography | Notes drafted by Claude with checkable sources |
| `work/`, `review/`, `build/` | Generated, git-ignored | Scripts |

## title.toml

```toml
code = "LIB-012"
test_title = false            # true only for LIB-Txx test titles; blocks --release

[meta]
short_title = "The Kybalion"
author = "Three Initiates"

[source]
scan = "~/Libellus Publishing/scans/LIB-012/kybalion-1908.pdf"
page_offset = 4               # scan page minus this = printed page number

[ocr]
lang = "eng"
extra_words = ["Kybalion", "Hermetic"]   # terms of art, so collation won't treat them as errors

[clean]
running_heads = ['^\d{1,3}\s+\S.{0,40}$']  # regexes for running heads to strip

[structure]
first_scan_page = 11
chapter_re = '^(CHAP\w{3,4}\s+\S{1,6}|INT\w{3,6}TION)\.?$'
renumber = true
```

## Dispute markers

Inside `master.md` an open disputed reading appears as `[[D0002]]` before reading
A. It disappears only when `sync.py` applies Jack's answer. A release build
refuses while any `[[D....]]` marker or open row in `disputes.md` remains.

## Chapter status values

The scripts use `Processing`, `Needs rework`, `Ready to read` (set by
`review.py`) and `Signed off` (which `build.py --release` requires, together with a
non-empty `signed_off`). Copy any other value exactly from the Notion Chapters
Status options. Keep the `status` in `chapters.toml` and the Notion Chapters row
in step.
