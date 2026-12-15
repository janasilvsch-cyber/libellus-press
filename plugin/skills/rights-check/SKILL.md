---
name: rights-check
description: Draft a public-domain rights card for a candidate Libellus title (Canada, US, UK/EU screening) with sourced death and publication dates, and put it on the Notion Titles row for Jack to approve. Use when a new title is proposed, when asked if a text is public domain, or before any editorial work on a title.
argument-hint: "<title or Notion Titles row>"
---

# Rights card

Arguments: `$ARGUMENTS`. Apply the `press-rules` skill first. This is screening,
not legal advice, and only Jack approves a card.

## Steps

1. Identify the exact edition to be copied: title, publisher, year, and the scan
   we would copy from (archive and item id). The card is for that edition only.
2. List **every person whose words we would copy**: author(s), translator(s),
   editor(s), anyone who wrote a preface or notes we would keep. Pseudonymous or
   collective authors: record the attribution scholarship accepts, and every
   candidate name.
3. For each, find the death date, and for the edition the first publication date.
   **Open every source you cite** and link it; a date without an opened source
   is not on the card.
4. Test against `checklists/rights.md`:
   - Canada: every contributor died in 1971 or earlier.
   - US: published 1930 or earlier (1931 or earlier from 1 Jan 2027), or a
     1931-1963 work never renewed (record the renewal search).
   - UK/EU: life + 70; note whether it clears for those stores.
   - Traps: translation newer than the original, modern editorial matter,
     posthumous or unpublished work, multi-author volumes.
5. Write the card on the Notion Titles row (Rights field and page body):
   contributors with dates and sources, verdict per territory, what we must not
   copy (later introductions, modern notes), and anything uncertain. Set Rights to
   a draft value (e.g. "Draft clear" or "Draft problem"), never "Approved by Jack".
6. Tell Jack in two or three lines: the verdict, anything he must decide, and the
   link to the row. Note the house rule that a lawyer reviews before the first
   flagship title.

## Format of the card

```
Edition: <title>, <publisher> <year>. Copy-text scan: <archive id/link>
Contributors: <name> (role) d. <year> [source] ...
Canada: clear/not clear because ...
US: clear/not clear because ...
UK/EU: clear/not clear because ...
Do not copy: ...
Open questions: ...
```
