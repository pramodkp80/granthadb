import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from migrate_phase1 import COUNT_TABLES, TABLES, migrate, missing_columns, row_counts


class Phase1MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "fixture.sqlite"
        self.backup = Path(self.directory.name) / "backup.sqlite"
        with closing(sqlite3.connect(self.database)) as connection, connection:
            for table in COUNT_TABLES:
                connection.execute(
                    f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, original_text TEXT)'
                )
                connection.execute(
                    f'INSERT INTO "{table}" VALUES (?, ?)', (1, "नमः । ನಮಃ")
                )

    def test_preview_does_not_write_database_or_backup(self):
        before = self.database.read_bytes()
        report = migrate(self.database, self.backup)
        self.assertEqual(report["status"], "dry-run")
        self.assertEqual(report["missing_columns"], {
            table: ["padaccheda", "anvaya"] for table in TABLES
        })
        self.assertEqual(self.database.read_bytes(), before)
        self.assertFalse(self.backup.exists())

    def test_backup_counts_original_content_nullable_columns_and_idempotency(self):
        report = migrate(self.database, self.backup, apply=True)
        self.assertEqual(report["status"], "migrated")
        self.assertEqual(report["before"], report["after"])
        with (
            closing(sqlite3.connect(self.backup)) as backup,
            closing(sqlite3.connect(self.database)) as db,
        ):
            self.assertEqual(row_counts(backup), row_counts(db))
            for table in TABLES:
                self.assertEqual(missing_columns(backup)[table], ["padaccheda", "anvaya"])
                self.assertEqual(missing_columns(db)[table], [])
                self.assertEqual(
                    db.execute(
                        f'SELECT original_text, padaccheda, anvaya FROM "{table}"'
                    ).fetchone(),
                    ("नमः । ನಮಃ", "", ""),
                )
                columns = {
                    row[1]: row for row in db.execute(f'PRAGMA table_info("{table}")')
                }
                for name in ("padaccheda", "anvaya"):
                    self.assertEqual(columns[name][2:5], ("TEXT", 0, "''"))
        database_bytes = self.database.read_bytes()
        backup_bytes = self.backup.read_bytes()
        self.assertEqual(
            migrate(self.database, self.backup, apply=True)["status"], "already migrated"
        )
        self.assertEqual(self.database.read_bytes(), database_bytes)
        self.assertEqual(self.backup.read_bytes(), backup_bytes)

    def test_existing_backup_is_not_overwritten(self):
        self.backup.write_bytes(b"preserve this backup")
        before = self.database.read_bytes()
        with self.assertRaises(FileExistsError):
            migrate(self.database, self.backup, apply=True)
        self.assertEqual(self.backup.read_bytes(), b"preserve this backup")
        self.assertEqual(self.database.read_bytes(), before)

    def test_partial_migration_adds_only_missing_columns(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("ALTER TABLE shlokas ADD COLUMN padaccheda TEXT DEFAULT ''")
            db.execute("UPDATE shlokas SET padaccheda = ?", ("नमः",))
        migrate(self.database, self.backup, apply=True)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(
                db.execute("SELECT padaccheda, anvaya FROM shlokas").fetchone(),
                ("नमः", ""),
            )

    def test_missing_database_is_not_created(self):
        missing = Path(self.directory.name) / "missing.sqlite"
        with self.assertRaises(FileNotFoundError):
            migrate(missing, self.backup, apply=True)
        self.assertFalse(missing.exists())
        self.assertFalse(self.backup.exists())

    def test_backup_cannot_be_database(self):
        with self.assertRaises(ValueError):
            migrate(self.database, self.database, apply=True)


if __name__ == "__main__":
    unittest.main()
