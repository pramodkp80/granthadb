"""
GranthaDB Ingestion CLI
=======================
Accepts a structured text block and inserts it into the correct level
of the hierarchy:

  Grantha → Shloka → Teeka → Tippani

Usage examples
──────────────
# Ingest a Shloka (default):
  python ingest.py --file shloka.txt --grantha "Sri Ramastavataravali" --no 1

# Ingest a Teeka (commentary on a Shloka):
  python ingest.py --file teeka.txt --type teeka --ref 1 --no 1
                                           ↑ shloka DB id
  python ingest.py --file teeka.txt --type teeka --ref 1 --no 1 --teeka-author "Sri Vedanta Desika"

# Ingest a Tippani (annotation on a Teeka):
  python ingest.py --file tippani.txt --type tippani --ref 1 --no 1
                                           ↑ teeka DB id
  python ingest.py --file tippani.txt --type tippani --ref 1 --no 1 --tippani-author "Swami Ramanuja"

Input can also come from stdin (pipe) or interactive paste (Ctrl-D).
"""

import sys
import argparse
import json

from config   import get_db_url
from models   import init_db, get_session, Grantha, Shloka, Teeka, Tippani
from parser   import parse_shloka_block
from sanskrit_workbench import merge_word_metadata
from workbench_metadata import DISCOURSE_ROLE_VALUES, REGISTER_VALUES


def get_or_create_grantha(session, name: str, author: str = "",
                          register: str = "") -> Grantha:
    if register and register not in REGISTER_VALUES:
        raise ValueError(f"Unsupported Grantha register: {register}")
    g = session.query(Grantha).filter_by(grantha_name=name).first()
    if not g:
        g = Grantha(grantha_name=name, author=author, register=register)
        session.add(g)
        session.flush()
        print(f"  ✦ New grantha created: '{name}' (id={g.id})")
    else:
        if register:
            g.register = register
        if author and not g.author:
            g.author = author
            session.flush()
        print(f"  ✦ Grantha found      : '{name}' (id={g.id})")
    return g


def upsert_shloka(session, grantha: Grantha, parsed: dict,
                  grantha_override: str | None,
                  number_override:  str | None) -> Shloka:

    grantha_name  = grantha_override or parsed["grantha_name"]
    shloka_number = number_override  or parsed["shloka_number"]

    # Re-fetch grantha if name was overridden
    if grantha_override and grantha_override != grantha.grantha_name:
        grantha = get_or_create_grantha(session, grantha_name)

    existing = (
        session.query(Shloka)
        .filter_by(grantha_id=grantha.id, shloka_number=shloka_number)
        .first()
    )

    if existing:
        existing.original_text       = parsed["original_text"]
        existing.transliteration     = parsed["transliteration"]
        existing.english_translation = parsed["english_translation"]
        existing.word_meanings       = merge_word_metadata(parsed["word_meanings"], existing.word_meanings or [])
        existing.overall_summary     = parsed["overall_summary"]
        for field in ("padaccheda", "anvaya"):
            if field in parsed:
                setattr(existing, field, parsed[field])
        action = "updated"
        shloka = existing
    else:
        shloka = Shloka(
            grantha_id          = grantha.id,
            shloka_number       = shloka_number,
            original_text       = parsed["original_text"],
            transliteration     = parsed["transliteration"],
            english_translation = parsed["english_translation"],
            word_meanings       = parsed["word_meanings"],
            overall_summary     = parsed["overall_summary"],
            padaccheda          = parsed.get("padaccheda", ""),
            anvaya              = parsed.get("anvaya", ""),
        )
        session.add(shloka)
        action = "inserted"

    session.commit()
    print(f"  ✦ Shloka #{shloka_number} {action} (id={shloka.id})")
    return shloka


# ── Teeka ──────────────────────────────────────────────────────────────

def upsert_teeka(session, shloka_id: int, parsed: dict,
                number_override: str | None, teeka_author: str,
                discourse_role: str = "") -> Teeka:

    if discourse_role and discourse_role not in DISCOURSE_ROLE_VALUES:
        raise ValueError(f"Unsupported discourse role: {discourse_role}")

    shloka = session.get(Shloka, shloka_id)
    if not shloka:
        print(f"  ✗ No shloka found with id={shloka_id}")
        sys.exit(1)
    print(f"  ✦ Shloka found        : #{shloka.shloka_number} (id={shloka.id})"
          f"  [{shloka.grantha.grantha_name}]")

    teeka_number = number_override or parsed["shloka_number"]
    existing = session.query(Teeka).filter_by(
        shloka_id=shloka_id, teeka_number=teeka_number).first()

    if existing:
        _fill_content(existing, parsed)
        if teeka_author:
            existing.teeka_author = teeka_author
        if discourse_role:
            existing.discourse_role = discourse_role
        action, obj = "updated", existing
    else:
        obj = Teeka(shloka_id=shloka_id, teeka_number=teeka_number,
                    teeka_author=teeka_author, discourse_role=discourse_role)
        _fill_content(obj, parsed)
        session.add(obj)
        action = "inserted"

    session.commit()
    print(f"  ✦ Teeka #{teeka_number} {action} (id={obj.id})")
    return obj


# ── Tippani ───────────────────────────────────────────────────────

def upsert_tippani(session, teeka_id: int, parsed: dict,
                  number_override: str | None, tippani_author: str,
                  discourse_role: str = "") -> Tippani:

    if discourse_role and discourse_role not in DISCOURSE_ROLE_VALUES:
        raise ValueError(f"Unsupported discourse role: {discourse_role}")

    teeka = session.get(Teeka, teeka_id)
    if not teeka:
        print(f"  ✗ No teeka found with id={teeka_id}")
        sys.exit(1)
    print(f"  ✦ Teeka found         : #{teeka.teeka_number} (id={teeka.id})"
          f"  [shloka_id={teeka.shloka_id}]")

    tippani_number = number_override or parsed["shloka_number"]
    existing = session.query(Tippani).filter_by(
        teeka_id=teeka_id, tippani_number=tippani_number).first()

    if existing:
        _fill_content(existing, parsed)
        if tippani_author:
            existing.tippani_author = tippani_author
        if discourse_role:
            existing.discourse_role = discourse_role
        action, obj = "updated", existing
    else:
        obj = Tippani(teeka_id=teeka_id, tippani_number=tippani_number,
                      tippani_author=tippani_author, discourse_role=discourse_role)
        _fill_content(obj, parsed)
        session.add(obj)
        action = "inserted"

    session.commit()
    print(f"  ✦ Tippani #{tippani_number} {action} (id={obj.id})")
    return obj


# ── Shared helpers ───────────────────────────────────────────────

def _fill_content(obj, parsed: dict):
    obj.original_text       = parsed["original_text"]
    obj.transliteration     = parsed["transliteration"]
    obj.english_translation = parsed["english_translation"]
    obj.word_meanings       = merge_word_metadata(parsed["word_meanings"], getattr(obj, "word_meanings", None) or [])
    obj.overall_summary     = parsed["overall_summary"]
    for field in ("padaccheda", "anvaya"):
        if field in parsed:
            setattr(obj, field, parsed[field])


def _print_summary(label: str, number: str, word_count: int,
                   summary: str, extra: str = ""):
    print("\n" + "─" * 60)
    if extra:
        print(f"  {extra}")
    print(f"  {label:<14}: #{number}")
    print(f"  Words parsed  : {word_count}")
    if summary:
        preview = summary[:120].replace("\n", " ")
        print(f"  Summary       : {preview}…")
    print("─" * 60)


def main():
    ap = argparse.ArgumentParser(
        description="Ingest a text block into GranthaDB (shloka / teeka / tippani)."
    )
    ap.add_argument("--file",           "-f", help="Path to input .txt file")
    ap.add_argument("--type",           "-t", default="shloka",
                    choices=["shloka", "teeka", "tippani"],
                    help="Record type to insert (default: shloka)")
    ap.add_argument("--no",             "-n", help="Override record number")
    # shloka-specific
    ap.add_argument("--grantha",        "-g", help="Grantha name (for shloka)")
    ap.add_argument("--author",         "-a", help="Grantha author (for shloka)")
    ap.add_argument("--register", choices=sorted(REGISTER_VALUES),
                    help="Optional Grantha register for shloka ingestion")
    # teeka / tippani
    ap.add_argument("--ref",            "-r", type=int,
                    help="Parent DB id: shloka id (for teeka) or teeka id (for tippani)")
    ap.add_argument("--teeka-author",         help="Author of the teeka")
    ap.add_argument("--tippani-author",       help="Author of the tippani")
    ap.add_argument("--discourse-role", choices=sorted(DISCOURSE_ROLE_VALUES),
                    help="Optional Teeka/Tippani discourse role")
    args = ap.parse_args()

    # ── Read input ──────────────────────────────────────────────────
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            raw_text = fh.read()
    elif not sys.stdin.isatty():
        raw_text = sys.stdin.read()
    else:
        print("Paste the text block below. Press Ctrl-D when done:\n")
        raw_text = sys.stdin.read()

    if not raw_text.strip():
        print("Error: no input text received.")
        sys.exit(1)

    # ── Parse ────────────────────────────────────────────────────────
    print("\nParsing …")
    parsed = parse_shloka_block(raw_text)

    # ── DB ───────────────────────────────────────────────────────────
    engine  = init_db(get_db_url())
    session = get_session(engine)

    if args.type == "shloka":
        grantha = get_or_create_grantha(
            session, args.grantha or parsed["grantha_name"], args.author or "",
            args.register or "")
        obj = upsert_shloka(session, grantha, parsed, args.grantha, args.no)
        author_str = f"  ({obj.grantha.author})" if obj.grantha.author else ""
        _print_summary("Shloka", obj.shloka_number, len(obj.word_meanings),
                       obj.overall_summary,
                       f"Grantha        : {obj.grantha.grantha_name}{author_str}")

    elif args.type == "teeka":
        if not args.ref:
            print("Error: --ref <shloka_id> is required for --type teeka")
            sys.exit(1)
        obj = upsert_teeka(session, args.ref, parsed, args.no,
                           args.teeka_author or "", args.discourse_role or "")
        _print_summary("Teeka", obj.teeka_number, len(obj.word_meanings),
                       obj.overall_summary,
                       f"Teeka author   : {obj.teeka_author or '—'}  "
                       f"[shloka_id={obj.shloka_id}]")

    elif args.type == "tippani":
        if not args.ref:
            print("Error: --ref <teeka_id> is required for --type tippani")
            sys.exit(1)
        obj = upsert_tippani(session, args.ref, parsed, args.no,
                             args.tippani_author or "", args.discourse_role or "")
        _print_summary("Tippani", obj.tippani_number, len(obj.word_meanings),
                       obj.overall_summary,
                       f"Tippani author : {obj.tippani_author or '—'}  "
                       f"[teeka_id={obj.teeka_id}]")


if __name__ == "__main__":
    main()
