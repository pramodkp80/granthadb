"""
GranthaDB Search CLI
====================
Search and browse shlokas, teekas, and tippani.

Usage:
  python search.py mercy
  python search.py "ocean of mercy"
  python search.py --grantha "Sri Ramastavataravali" surrender
  python search.py --list-granthas
  python search.py --show 1              # show shloka by DB id
  python search.py --show-teeka 1        # show teeka by DB id
  python search.py --show-tippani 1      # show tippani by DB id
  python search.py --show 1 --with-teeka # show shloka + all its teekas + tippani
"""

import argparse
import re
from typing import Optional

from sqlalchemy import or_, func, Text

from config import get_db_url
from models import init_db, get_session, Grantha, Shloka, Teeka, Tippani


def highlight(text: str, keyword: str) -> str:
    """Wrap keyword occurrences in >>> ... <<< for terminal visibility."""
    return re.sub(f"({re.escape(keyword)})", r">>>\1<<<", text, flags=re.I)


def search_shlokas(session, keyword: str, grantha_filter: Optional[str] = None):
    """
    Search in english_translation, overall_summary, and the JSON word_meanings field.
    Uses SQLite LIKE / PostgreSQL ILIKE for broad compatibility.
    """
    kw = f"%{keyword}%"

    q = session.query(Shloka).join(Grantha)

    if grantha_filter:
        q = q.filter(func.lower(Grantha.grantha_name).contains(grantha_filter.lower()))

    # Search transliteration, english_translation and overall_summary columns
    q = q.filter(
        or_(
            Shloka.transliteration.ilike(kw),
            Shloka.english_translation.ilike(kw),
            Shloka.overall_summary.ilike(kw),
            # Cast JSON word_meanings to text for a broad search
            func.cast(Shloka.word_meanings, Text).ilike(kw)
        )
    )

    return q.order_by(Grantha.grantha_name, Shloka.shloka_number).all()


def _print_content_block(obj, keyword: str = "", indent: str = ""):
    if obj.transliteration:
        print(f"{indent}\n{indent}── Transliteration ──")
        txt = highlight(obj.transliteration, keyword) if keyword else obj.transliteration
        for line in txt.splitlines():
            print(f"{indent}{line}")

    if obj.english_translation:
        print(f"{indent}\n{indent}── English Translation ──")
        txt = highlight(obj.english_translation, keyword) if keyword else obj.english_translation
        print(f"{indent}{txt}")

    if obj.word_meanings:
        print(f"{indent}\n{indent}── Word-by-Word Meanings ──")
        for item in obj.word_meanings:
            w  = item.get("word", "")
            sc = item.get("script_word", "")
            mn = item.get("meaning", "")
            sc_part = f" ({sc})" if sc else ""
            line = f"{indent}  • {w}{sc_part}: {mn}"
            print(highlight(line, keyword) if keyword else line)

    if obj.overall_summary:
        print(f"{indent}\n{indent}── Overall Summary ──")
        txt = highlight(obj.overall_summary, keyword) if keyword else obj.overall_summary
        print(f"{indent}{txt}")


def print_shloka(shloka: Shloka, keyword: str = "", with_teeka: bool = False):
    bar = "═" * 64
    print(f"\n{bar}")
    author_str = f"  ({shloka.grantha.author})" if shloka.grantha.author else ""
    print(f"  Grantha  : {shloka.grantha.grantha_name}{author_str}")
    print(f"  Shloka # : {shloka.shloka_number}   (DB id={shloka.id})")
    print(bar)

    _print_content_block(shloka, keyword)

    if with_teeka and shloka.teekas:
        print(f"\n  ┌─ {len(shloka.teekas)} Teeka(s) ──────────────────────────────────────")
        for teeka in shloka.teekas:
            print_teeka(teeka, keyword, indent="  │  ")
            if teeka.tippani_list:
                print(f"  │  ┌─ {len(teeka.tippani_list)} Tippani(s) ──────────────────────────")
                for tp in teeka.tippani_list:
                    print_tippani(tp, keyword, indent="  │  │  ")
                print("  │  └─────────────────────────────────────────────")
        print("  └─────────────────────────────────────────────────────")

    print()


def print_teeka(teeka: Teeka, keyword: str = "", indent: str = ""):
    bar = "═" * 64
    author_str = f"  ({teeka.teeka_author})" if teeka.teeka_author else ""
    print(f"\n{indent}{bar}")
    print(f"{indent}  Teeka #  : {teeka.teeka_number}{author_str}   (DB id={teeka.id})  [shloka_id={teeka.shloka_id}]")
    print(f"{indent}{bar}")
    _print_content_block(teeka, keyword, indent)
    print()


def print_tippani(tippani: Tippani, keyword: str = "", indent: str = ""):
    bar = "─" * 64
    author_str = f"  ({tippani.tippani_author})" if tippani.tippani_author else ""
    print(f"\n{indent}{bar}")
    print(f"{indent}  Tippani #: {tippani.tippani_number}{author_str}   (DB id={tippani.id})  [teeka_id={tippani.teeka_id}]")
    print(f"{indent}{bar}")
    _print_content_block(tippani, keyword, indent)
    print()


def main():
    ap = argparse.ArgumentParser(description="Search GranthaDB shlokas, teekas and tippani.")
    ap.add_argument("keyword", nargs="?", help="Keyword or phrase to search")
    ap.add_argument("--grantha",       "-g", help="Limit search to a specific grantha (partial match)")
    ap.add_argument("--list-granthas", "-l", action="store_true", help="List all granthas in the DB")
    ap.add_argument("--show",          "-s", type=int, metavar="ID", help="Show a shloka by its DB id")
    ap.add_argument("--show-teeka",          type=int, metavar="ID", help="Show a teeka by its DB id")
    ap.add_argument("--show-tippani",        type=int, metavar="ID", help="Show a tippani by its DB id")
    ap.add_argument("--with-teeka",    "-w", action="store_true",
                    help="When showing a shloka, also display its teekas and tippani")
    args = ap.parse_args()

    engine  = init_db(get_db_url())
    session = get_session(engine)

    # ── List granthas ────────────────────────────────────────────────
    if args.list_granthas:
        granthas = session.query(Grantha).order_by(Grantha.grantha_name).all()
        if not granthas:
            print("No granthas found in the database yet.")
        else:
            print(f"{'ID':>4}  {'Grantha Name':<50}  {'Author':<40}  Shlokas")
            print("─" * 100)
            for g in granthas:
                print(f"{g.id:>4}  {g.grantha_name:<50}  {g.author or '—':<40}  {len(g.shlokas)}")
        return

    # ── Show by ID ───────────────────────────────────────────────────
    if args.show:
        shloka = session.get(Shloka, args.show)
        if not shloka:
            print(f"No shloka with id={args.show}")
        else:
            print_shloka(shloka, with_teeka=args.with_teeka)
        return

    if args.show_teeka:
        teeka = session.get(Teeka, args.show_teeka)
        if not teeka:
            print(f"No teeka with id={args.show_teeka}")
        else:
            print_teeka(teeka)
            if teeka.tippani_list:
                print(f"  └─ {len(teeka.tippani_list)} Tippani(s):")
                for tp in teeka.tippani_list:
                    print_tippani(tp, indent="    ")
        return

    if args.show_tippani:
        tp = session.get(Tippani, args.show_tippani)
        if not tp:
            print(f"No tippani with id={args.show_tippani}")
        else:
            print_tippani(tp)
        return

    # ── Keyword search ───────────────────────────────────────────────
    if not args.keyword:
        ap.print_help()
        return

    results = search_shlokas(session, args.keyword, args.grantha)
    if not results:
        print(f'\nNo results found for "{args.keyword}".')
    else:
        print(f'\nFound {len(results)} shloka(s) matching "{args.keyword}":')
        for s in results:
            print_shloka(s, keyword=args.keyword)


if __name__ == "__main__":
    main()
