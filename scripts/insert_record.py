"""Insert/update a Shloka, Teeka or Tippani from a JSON file, covering ALL columns.

Usage:
  python scripts/insert_record.py record.json            # dry run (default)
  python scripts/insert_record.py record.json --apply    # backup DB, then write
  python scripts/insert_record.py --lookup "Tattva"      # list granthas/shlokas/teekas ids

The file may hold one record (object) or a list of records applied in order.
JSON keys: type (shloka|teeka|tippani), parent, number, author (teeka/tippani),
  register (on a Shloka's Grantha), discourse_role (on Teeka/Tippani),
  original_text, transliteration, kannada_transliteration, english_translation,
  padaccheda, anvaya, kannada_anuvada, overall_summary,
  word_meanings [{word, script_word, meaning}]
  parent: shloka -> {"grantha": "name", "author": "", "description": ""}
          teeka  -> {"shloka_id": N}  or {"grantha": "name", "shloka_number": "1"}
          tippani-> {"teeka_id": N}   or {"grantha", "shloka_number", "teeka_number"}
  Natural-key parents can point at records created earlier in the same list.
Flags: --apply (write, one backup per run), --insert-only (fail instead of updating existing)
"""
import argparse, json, shutil, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config import get_db_url, SQLITE_PATH, DB_TYPE  # noqa: E402
from models import init_db, get_session, Grantha, Shloka, Teeka, Tippani  # noqa: E402
from sanskrit_workbench import script_variants, validate_words  # noqa: E402
from workbench_metadata import DISCOURSE_ROLE_VALUES, REGISTER_VALUES  # noqa: E402

CONTENT = ["original_text", "transliteration", "kannada_transliteration",
           "padaccheda", "anvaya",
           "english_translation", "kannada_anuvada", "overall_summary"]


def lookup(s, term):
    t = term.lower()
    for g in s.query(Grantha).order_by(Grantha.id):
        if t in g.grantha_name.lower():
            print(f"Grantha {g.id}: {g.grantha_name}  (shlokas={len(g.shlokas)})")
            for sh in sorted(g.shlokas, key=lambda x: x.id):
                print(f"  Shloka id={sh.id} no={sh.shloka_number} teekas={len(sh.teekas)}")
                for tk in sh.teekas:
                    print(f"    Teeka id={tk.id} no={tk.teeka_number} by {tk.teeka_author!r} tippani={len(tk.tippani_list)}")


def validate(d):
    errs = []
    if d.get("type") not in ("shloka", "teeka", "tippani"):
        errs.append("type must be shloka|teeka|tippani")
    if not str(d.get("number", "")).strip():
        errs.append("number is required")
    parent = d.get("parent", {})
    if not isinstance(parent, dict):
        errs.append("parent must be an object")
        parent = {}
    if not any(d.get(k) for k in (*CONTENT, "word_meanings")):
        errs.append("no content fields provided")
    register = d.get("register", parent.get("register", ""))
    if not isinstance(register, str) or register not in REGISTER_VALUES | {""}:
        errs.append("register must be a supported Grantha register")
    discourse_role = d.get("discourse_role", "")
    if (not isinstance(discourse_role, str)
            or discourse_role not in DISCOURSE_ROLE_VALUES | {""}):
        errs.append("discourse_role must be a supported commentary role")
    if d.get("type") == "shloka" and d.get("discourse_role"):
        errs.append("discourse_role is only supported for teeka and tippani records")
    if d.get("type") != "shloka" and register:
        errs.append("register is only supported on a Grantha/shloka parent")
    try:
        validate_words(d.get("word_meanings", []))
        for field in ("padaccheda", "anvaya"):
            if field in d:
                if d[field] is not None and not isinstance(d[field], str):
                    raise ValueError(f"{field} must be text or null.")
                script_variants(d[field])
    except ValueError as error:
        errs.append(str(error))
    return errs


def resolve_parent(s, typ, p):
    if typ == "shloka":
        return p.get("grantha", "")
    if typ == "teeka":
        if "shloka_id" in p:
            return s.get(Shloka, p["shloka_id"])
        g = s.query(Grantha).filter_by(grantha_name=p.get("grantha", "")).first()
        return g and s.query(Shloka).filter_by(
            grantha_id=g.id, shloka_number=str(p.get("shloka_number", ""))).first()
    if "teeka_id" in p:
        return s.get(Teeka, p["teeka_id"])
    sh = resolve_parent(s, "teeka", p)
    return sh and s.query(Teeka).filter_by(
        shloka_id=sh.id, teeka_number=str(p.get("teeka_number", ""))).first()


def upsert(s, d, insert_only):
    errs = validate(d)
    if errs:
        raise ValueError("; ".join(errs))
    typ, num, p = d["type"], str(d["number"]).strip(), d.get("parent", {})
    if typ == "shloka":
        g = s.query(Grantha).filter_by(grantha_name=p.get("grantha", "")).first()
        if not g:
            if not p.get("grantha"):
                raise ValueError("parent.grantha required")
            g = Grantha(grantha_name=p["grantha"], author=p.get("author", ""),
                        description=p.get("description", ""),
                        register=d.get("register", p.get("register", "")))
            s.add(g); s.flush()
            print(f"+ new Grantha '{g.grantha_name}'")
        elif d.get("register") or p.get("register"):
            g.register = d.get("register", p.get("register", ""))
        model, key = Shloka, dict(grantha_id=g.id, shloka_number=num)
    else:
        parent = resolve_parent(s, typ, p)
        if not parent:
            raise ValueError(f"parent not found: {p}")
        if typ == "teeka":
            model, key = Teeka, dict(shloka_id=parent.id, teeka_number=num)
        else:
            model, key = Tippani, dict(teeka_id=parent.id, tippani_number=num)
    obj = s.query(model).filter_by(**key).first()
    if obj and insert_only:
        raise ValueError(f"{typ} #{num} already exists (--insert-only)")
    action = "UPDATE" if obj else "INSERT"
    if not obj:
        obj = model(**key); s.add(obj)
    for k in CONTENT:
        if k in d:
            setattr(obj, k, d[k])
    if "word_meanings" in d:
        obj.word_meanings = d["word_meanings"]
    if typ != "shloka" and "author" in d:
        setattr(obj, "teeka_author" if typ == "teeka" else "tippani_author", d["author"])
    if typ != "shloka" and "discourse_role" in d:
        obj.discourse_role = d["discourse_role"]
    s.flush()
    print(f"{action} {typ} #{num} id={obj.id} words={len(d.get('word_meanings', []))}")
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--insert-only", action="store_true")
    ap.add_argument("--lookup")
    a = ap.parse_args()
    if DB_TYPE != "sqlite":
        sys.exit("Only sqlite backup is supported by this script.")
    engine = init_db(get_db_url())
    s = get_session(engine)
    if a.lookup is not None:
        return lookup(s, a.lookup)
    data = json.loads(Path(a.file).read_text(encoding="utf-8"))
    records = data if isinstance(data, list) else [data]
    try:
        for i, d in enumerate(records, 1):
            upsert(s, d, a.insert_only)
    except ValueError as e:
        s.rollback()
        sys.exit(f"Record {i} rejected, nothing written: {e}")
    if not a.apply:
        s.rollback(); print("Dry run only. Re-run with --apply to write."); return
    bak = ROOT / "Backup" / f"granthadb.pre-insert-{datetime.now():%Y%m%d-%H%M%S}.sqlite"
    shutil.copy2(SQLITE_PATH, bak)
    s.commit()
    print(f"Committed {len(records)} record(s). Backup: {bak.name}")


if __name__ == "__main__":
    main()
