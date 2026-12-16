"""Back up SQLite, then add optional register and discourse-role metadata.

Preview: .venv/bin/python migrate_phase4.py
Apply:   .venv/bin/python migrate_phase4.py --apply

The migration never initializes ORM tables and never overwrites a backup.
Use --classify-existing to assign the supplied register values to existing
Grantha IDs 1–3, but only where their register is currently blank.
"""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COUNT_TABLES = ("granthas", "shlokas", "teekas", "tippani")
COLUMNS = {
    "granthas": ("register",),
    "teekas": ("discourse_role",),
    "tippani": ("discourse_role",),
}
EXISTING_REGISTERS = {1: "stotra", 2: "shastra_prakarana", 3: "shastra_prakarana"}


def row_counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {
        table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in COUNT_TABLES
    }


def missing_columns(connection: sqlite3.Connection) -> dict[str, list[str]]:
    missing = {}
    for table, columns in COLUMNS.items():
        existing = {
            row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
        }
        if not existing:
            raise ValueError(f"Required table is missing: {table}")
        missing[table] = [column for column in columns if column not in existing]
    return missing


def pending_classifications(connection: sqlite3.Connection) -> list[int]:
    columns = {row[1] for row in connection.execute('PRAGMA table_info("granthas")')}
    if "register" not in columns:
        return []
    return [
        row[0] for row in connection.execute(
            "SELECT id FROM granthas WHERE id IN (1, 2, 3) "
            "AND COALESCE(register, '') = '' ORDER BY id"
        )
    ]


def migrate(database: Path, backup: Path | None = None, *, apply: bool = False,
            classify_existing: bool = False) -> dict:
    database = database.resolve(strict=True)
    if backup is None:
        backup = ROOT / "Backup" / (
            f"granthadb_pre_phase4-{datetime.now():%Y%m%d-%H%M%S}.sqlite"
        )
    backup = backup.resolve()
    if backup == database:
        raise ValueError("Backup and database paths must differ.")

    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
        before = row_counts(source)
        missing = missing_columns(source)
        report = {"before": before, "after": before, "missing_columns": missing}
        should_classify = classify_existing and bool(pending_classifications(source))
        if not apply or (not any(missing.values()) and not should_classify):
            return {**report, "status": "dry-run" if not apply else "already migrated"}

    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as target:
        target.execute("BEGIN IMMEDIATE")
        try:
            before = row_counts(target)
            missing = missing_columns(target)
            should_classify = classify_existing and (
                bool(missing["granthas"]) or bool(pending_classifications(target))
            )
            if not any(missing.values()) and not should_classify:
                target.rollback()
                return {
                    "before": before, "after": before, "missing_columns": missing,
                    "status": "already migrated",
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
            classified = []
            if should_classify:
                for grantha_id, register in EXISTING_REGISTERS.items():
                    cursor = target.execute(
                        "UPDATE granthas SET register = ? "
                        "WHERE id = ? AND COALESCE(register, '') = ''",
                        (register, grantha_id),
                    )
                    if cursor.rowcount:
                        classified.append(grantha_id)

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
        "classified_granthas": classified,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / "granthadb.sqlite")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--apply", action="store_true", help="Back up and migrate.")
    parser.add_argument(
        "--classify-existing", action="store_true",
        help="Assign stotra/shastra_prakarana to Grantha IDs 1–3 if blank.",
    )
    args = parser.parse_args()
    try:
        report = migrate(
            args.database, args.backup, apply=args.apply,
            classify_existing=args.classify_existing,
        )
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        parser.exit(1, f"Phase 4 migration failed: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
