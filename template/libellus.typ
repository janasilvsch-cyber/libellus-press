// Libellus house template, version 0 (prototype).
// One template for every title. A build passes in the title's metadata and
// the body (converted from master.md by pipeline/build.py).
//
// Design decisions still open for Jack: typeface (Libertinus Serif is a
// placeholder that ships with Typst), cover system, series mark.

#let M = (inside: 0.875in, outside: 0.7in, top: 0.8in, bottom: 0.85in)
#let ink-soft = luma(105)

// Source-edition page marker: a thin bar in the text and the source page
// number in the outer margin, so scholars can cite either edition.
#let pg(n) = context {
  let pos = here().position()
  let odd = calc.odd(here().page())
  let x = if odd { page.width - M.outside + 7pt } else { M.outside - 7pt - 1.6em }
  box(width: 0pt, place(top + left, dx: x - pos.x, dy: 0.15em,
    text(size: 6.5pt, fill: ink-soft, font: "Libertinus Serif")[#n]))
  text(fill: luma(170), size: 0.85em)[|]
}

// A disputed reading not yet resolved. Draft builds show reading A in red;
// release builds refuse to run while any are open.
#let dispute(id, reading) = highlight(fill: rgb("#f6c9c4"), extent: 1pt)[#reading#super(text(size: 5pt, fill: rgb("#9b2b1e"))[#id])]
// A row of asterisks in the copy-text ("* * * *", an omission or section break)
// comes from Pandoc as a horizontal rule: set it as a spaced asterism.
#let horizontalrule = align(center, block(above: 1.1em, below: 1.1em)[\* #h(1.6em) \* #h(1.6em) \* #h(1.6em) \*])


#let libellus(
  title: "",
  author: "",
  editor: "The Editor, Libellus",
  draft: true,
  chapter-label: "Chapter",
  body,
) = {
  set document(title: title, author: author)
  set page(
    width: 6in, height: 9in,
    margin: M,
    header: context {
      let n = here().page()
      if n > 2 {
        set text(size: 7.5pt, fill: ink-soft, tracking: 0.06em)
        if calc.odd(n) { h(1fr); upper(title) } else { upper(author) }
      }
    },
    footer: context {
      let n = here().page()
      if n > 2 {
        set text(size: 8pt, fill: ink-soft)
        if calc.odd(n) { h(1fr); str(n) } else { str(n) }
      }
      if draft { place(bottom + center, dy: 0.35in, text(6pt, fill: rgb("#b03a2e"))[DRAFT · not for sale]) }
    },
  )
  set text(font: "Libertinus Serif", size: 10.5pt, lang: "en", hyphenate: true)
  set par(justify: true, leading: 0.62em, first-line-indent: 1.1em, spacing: 0.62em)
  show heading.where(level: 1): it => {
    pagebreak(weak: true, to: "odd")
    v(1.1in)
    set align(center)
    set par(first-line-indent: 0pt)
    if chapter-label != "" {
      text(size: 9pt, tracking: 0.18em, fill: ink-soft, upper(chapter-label))
      v(0.4em)
    }
    text(size: 15pt, weight: "regular", it.body)
    v(0.6in)
  }

  // Half-title and title page.
  page(header: none, footer: none)[
    #v(2.6in)
    #align(center, text(size: 13pt, tracking: 0.1em, upper(title)))
  ]
  page(header: none, footer: none)[]
  page(header: none, footer: none)[
    #set align(center)
    #v(1.6in)
    #text(size: 22pt)[#title]
    #v(0.5em)
    #text(size: 11pt, style: "italic")[#author]
    #v(1fr)
    #text(size: 9pt, tracking: 0.22em)[LIBELLUS]
    #v(0.3in)
  ]
  body
}
