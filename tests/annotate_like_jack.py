"""Mark up a review PDF the way Jack would in Acrobat (for the fixture test)."""
import sys

import pymupdf

src, dst = sys.argv[1], sys.argv[2]
d = pymupdf.open(src)
p = d[0]
for did in ("D0001",):
    hits = p.search_for(did)
    if hits:
        p.add_text_annot((hits[0].x1 + 2, hits[0].y0), "A").update()
s = p.add_strikeout_annot(p.search_for("quietly")[0])
s.set_info(content="silently")
s.update()
d.save(dst)
