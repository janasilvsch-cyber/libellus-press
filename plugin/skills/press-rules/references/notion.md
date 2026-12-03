# Notion and scheduled work

All press databases live in Jack's personal Notion workspace under the page
**Libellus Publishing (staging)** (page id `4290d629a4948110b241d58640f6af18`).
Use the Notion connector; if it is not connected in this session, say so and
work from the repo alone.

| Database | Data source | Used for |
| --- | --- | --- |
| Titles | `collection://4290d629-a494-81d0-95d4-000b096f013f` | One row per title: code, Stage, Rights (rights card), market fields (YouTube searches/mo, Best competitor, Community fit, Suggested wave) |
| Chapters | `collection://4290d629-a494-81d9-8065-000b5ea32e8d` | One row per chapter: status, Jack's sign-off. Mirrored in `chapters.toml` |
| Prospects | `collection://4290d629-a494-8101-9871-000b9e70d131` | Outreach prospects; only Jack approves them |
| Outreach log | `collection://4290d629-a494-8117-93c7-000bad7229ce` | Every message actually sent |
| Marketing reports | `collection://42b0d629-a494-819f-b432-000b7b920ba5` | One weekly report page with "Your actions this week" |

The ids were correct on 2026-12-03. If one fails, search Notion for the database
by name under Libellus Publishing (staging).

## Scheduled tasks (claude.ai)

- **Libellus Title Scout**: Tuesdays 6:48 PM Toronto. Finds candidate titles and
  adds them to Titles for Jack's approve/reject.
- **Libellus Marketing Report**: Mondays 6:37 PM Toronto. Market check, up to 10
  new Prospects, drafts (never sends) emails for approved prospects, writes one
  Marketing reports page.

## Sync rules

- Moving a chapter forward: update `chapters.toml` and the Notion Chapters row in
  the same step.
- Never set Rights to "Approved by Jack", a chapter to "Signed off", or a
  Prospect to approved. Those are Jack's clicks.
