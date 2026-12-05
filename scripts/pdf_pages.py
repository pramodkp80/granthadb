"""Prepare a PDF book for page-by-page reading by the Scribe agent.

  python scripts/pdf_pages.py info book.pdf
  python scripts/pdf_pages.py text book.pdf 3 5          # embedded text of pages 3-5 (1-based)
  python scripts/pdf_pages.py render book.pdf 3 5 --out /tmp/book_pages [--dpi 150]

`render` writes page-0003.png ... for the agent to view as images (needed for
scanned books or when embedded text has broken Devanagari/Kannada encoding).
"""
import argparse
import sys
from pathlib import Path

import pymupdf as fitz


def page_range(doc, a, b):
    a = max(1, a or 1)
    b = min(len(doc), b or a)
    return range(a - 1, b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["info", "text", "render"])
    ap.add_argument("pdf")
    ap.add_argument("first", nargs="?", type=int)
    ap.add_argument("last", nargs="?", type=int)
    ap.add_argument("--out", default="/tmp/granthadb_pages")
    ap.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    doc = fitz.open(a.pdf)
    if a.cmd == "info":
        chars = sum(len(doc[i].get_text().strip()) for i in range(min(len(doc), 10)))
        print(f"pages={len(doc)} metadata={doc.metadata}")
        print(f"embedded_text_chars_in_first_10_pages={chars}"
              + ("  (looks scanned: use render)" if chars < 200 else ""))
        return
    if a.first is None:
        sys.exit("first page required")
    if a.cmd == "text":
        for i in page_range(doc, a.first, a.last):
            print(f"\n===== PAGE {i + 1} =====\n{doc[i].get_text()}")
        return
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in page_range(doc, a.first, a.last):
        f = out / f"page-{i + 1:04d}.png"
        doc[i].get_pixmap(dpi=a.dpi).save(f)
        print(f)


if __name__ == "__main__":
    main()
