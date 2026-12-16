"""Back up SQLite, then add the optional Applied Sanskrit Workbench columns.

Preview: .venv/bin/python migrate_phase1.py
Apply:   .venv/bin/python migrate_phase1.py --apply

No Flask or ORM imports: inspecting an old database must not initialize tables.
An existing backup is never overwritten.
"""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TABLES = ("shlokas", "teekas", "tippani")
COUNT_TABLES = ("granthas", *TABLES)
COLUMNS = ("padaccheda", "anvaya")


def row_counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {
        table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in COUNT_TABLES
    }


def missing_columns(connection: sqlite3.Connection) -> dict[str, list[str]]:
    missing = {}
    for table in TABLES:
        existing = {
            row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
        }
        if not existing:
            raise ValueError(f"Required table is missing: {table}")
        missing[table] = [column for column in COLUMNS if column not in existing]
    return missing


def migrate(database: Path, backup: Path, *, apply: bool = False) -> dict:
    database = database.resolve(strict=True)
    backup = backup.resolve()
    if backup == database:
        raise ValueError("Backup and database paths must differ.")

    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
        before = row_counts(source)
        missing = missing_columns(source)
        report = {"before": before, "after": before, "missing_columns": missing}
        if not apply or not any(missing.values()):
            return {**report, "status": "dry-run" if not apply else "already migrated"}

    # Lock writers before taking the backup so counts and the snapshot agree.
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as target:
        target.execute("BEGIN IMMEDIATE")
        try:
            before = row_counts(target)
            missing = missing_columns(target)
            if not any(missing.values()):
                target.rollback()
                return {
                    "before": before, "after": before,
                    "missing_columns": missing, "status": "already migrated",
                }

            backup.parent.mkdir(parents=True, exist_ok=True)
            with backup.open("xb"):
                pass
            with (
                closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source,
                closing(sqlite3.connect(backup)) as snapshot,
            ):
                source.backup(snapshot)
                if snapshot.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError(f"Backup failed integrity check: {backup}")
                if row_counts(snapshot) != before:
                    raise RuntimeError("Backup row counts do not match the database.")

            for table, columns in missing.items():
                for column in columns:
                    target.execute(
                        f'ALTER TABLE "{table}" ADD COLUMN "{column}" TEXT DEFAULT \'\''
                    )
            after = row_counts(target)
            if after != before:
                raise RuntimeError("Row counts changed; migration will be rolled back.")
            if any(missing_columns(target).values()):
                raise RuntimeError("Migration did not add every required column.")
            if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise RuntimeError("Database failed integrity check after migration.")
            target.commit()
        except Exception:
            target.rollback()
            raise

    return {
        "status": "migrated", "backup": str(backup),
        "before": before, "after": after, "added_columns": missing,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / "granthadb.sqlite")
    parser.add_argument(
        "--backup", type=Path, default=ROOT / "Backup" / "granthadb_pre_phase1.sqlite"
    )
    parser.add_argument("--apply", action="store_true", help="Back up and migrate.")
    args = parser.parse_args()
    try:
        report = migrate(args.database, args.backup, apply=args.apply)
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        parser.exit(1, f"Phase 1 migration failed: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
