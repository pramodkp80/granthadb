"""Persistent learnings for the GranthaDB Scribe agent (memory/scribe_memory.json).

  scribe_memory.py resolve "Sa.Ti"                    # author abbreviation -> canonical
  scribe_memory.py add-author "Sa.Ti" "Sri Satyadharma Teertharu" --role tippani [--book "Tattvasankhyana"] [--source "user, 2026-10-20"]
  scribe_memory.py add-note "text" [--book B] [--category layout|numbering|script|ocr|other]
  scribe_memory.py list [--book B]

Only add entries the user has stated or confirmed. Authors stored here are a lookup aid:
the agent must still ask when a match is missing, ambiguous, or role/book differs.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "memory" / "scribe_memory.json"


def load():
    if PATH.exists():
        return json.loads(PATH.read_text(encoding="utf-8"))
    return {"authors": [], "notes": []}


def save(m):
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def norm(s):
    return re.sub(r"[\s.\-:]+", "", s).lower()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resolve"); r.add_argument("abbr")
    a = sub.add_parser("add-author")
    a.add_argument("abbr"); a.add_argument("canonical")
    a.add_argument("--role", choices=["teeka", "tippani", "grantha", "any"], default="any")
    a.add_argument("--book", default="*"); a.add_argument("--source", default=f"user, {date.today()}")
    n = sub.add_parser("add-note"); n.add_argument("text")
    n.add_argument("--book", default="*"); n.add_argument("--category", default="other")
    n.add_argument("--source", default=f"user, {date.today()}")
    l = sub.add_parser("list"); l.add_argument("--book")
    x = ap.parse_args()
    m = load()
    if x.cmd == "resolve":
        hits = [e for e in m["authors"] if norm(e["abbr"]) == norm(x.abbr)]
        print(json.dumps(hits, ensure_ascii=False, indent=2) if hits else "NO MATCH: ask the user")
    elif x.cmd == "add-author":
        for e in m["authors"]:
            if norm(e["abbr"]) == norm(x.abbr) and e["book"] == x.book and e["role"] == x.role:
                if e["canonical"] != x.canonical:
                    sys.exit(f"CONFLICT: {x.abbr} already maps to {e['canonical']!r}; ask the user which is right.")
                print("already known"); return
        m["authors"].append({"abbr": x.abbr, "canonical": x.canonical, "role": x.role,
                             "book": x.book, "source": x.source})
        save(m); print(f"saved: {x.abbr} -> {x.canonical} ({x.role}, book={x.book})")
    elif x.cmd == "add-note":
        m["notes"].append({"text": x.text, "book": x.book, "category": x.category, "source": x.source})
        save(m); print("saved note")
    else:
        for e in m["authors"]:
            if not x.book or e["book"] in ("*", x.book):
                print(f"AUTHOR {e['abbr']!r} = {e['canonical']!r} [{e['role']}, book={e['book']}] ({e['source']})")
        for e in m["notes"]:
            if not x.book or e["book"] in ("*", x.book):
                print(f"NOTE [{e['category']}, book={e['book']}] {e['text']} ({e['source']})")


if __name__ == "__main__":
    main()
