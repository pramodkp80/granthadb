import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from migrate_phase4 import COUNT_TABLES, COLUMNS, migrate, missing_columns, row_counts


class Phase4MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "fixture.sqlite"
        self.backup = Path(self.directory.name) / "backup.sqlite"
        with closing(sqlite3.connect(self.database)) as db, db:
            for table in COUNT_TABLES:
                db.execute(
                    f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, original_text TEXT)'
                )
                db.execute(
                    f'INSERT INTO "{table}" VALUES (?, ?)', (1, "स्वरः॑ । ಕನ್ನಡಃ॒")
                )

    def test_dry_run_changes_neither_database_nor_backup(self):
        before = self.database.read_bytes()
        result = migrate(self.database, self.backup)
        self.assertEqual(result["status"], "dry-run")
        self.assertEqual(result["missing_columns"], {
            table: list(columns) for table, columns in COLUMNS.items()
        })
        self.assertEqual(self.database.read_bytes(), before)
        self.assertFalse(self.backup.exists())

    def test_apply_backs_up_adds_nullable_fields_and_preserves_rows_and_unicode(self):
        result = migrate(self.database, self.backup, apply=True)
        self.assertEqual(result["status"], "migrated")
        self.assertEqual(result["before"], result["after"])
        with closing(sqlite3.connect(self.backup)) as backup, closing(
            sqlite3.connect(self.database)
        ) as db:
            self.assertEqual(row_counts(backup), row_counts(db))
            for table, columns in COLUMNS.items():
                self.assertEqual(missing_columns(db)[table], [])
                for column in columns:
                    info = next(
                        row for row in db.execute(f'PRAGMA table_info("{table}")')
                        if row[1] == column
                    )
                    self.assertEqual(info[3], 0)
                    self.assertEqual(info[4], "''")
            self.assertEqual(
                db.execute("SELECT original_text FROM shlokas").fetchone()[0],
                "स्वरः॑ । ಕನ್ನಡಃ॒",
            )

    def test_idempotent_apply_does_not_replace_backup_or_database(self):
        migrate(self.database, self.backup, apply=True)
        database_bytes = self.database.read_bytes()
        backup_bytes = self.backup.read_bytes()
        self.assertEqual(
            migrate(self.database, self.backup, apply=True)["status"],
            "already migrated",
        )
        self.assertEqual(self.database.read_bytes(), database_bytes)
        self.assertEqual(self.backup.read_bytes(), backup_bytes)

    def test_existing_backup_is_never_overwritten(self):
        self.backup.write_bytes(b"keep")
        before = self.database.read_bytes()
        with self.assertRaises(FileExistsError):
            migrate(self.database, self.backup, apply=True)
        self.assertEqual(self.backup.read_bytes(), b"keep")
        self.assertEqual(self.database.read_bytes(), before)

    def test_optional_classification_only_fills_blank_registers(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("ALTER TABLE granthas ADD COLUMN register TEXT DEFAULT ''")
            db.execute("UPDATE granthas SET register = 'veda' WHERE id = 3")
        result = migrate(
            self.database, self.backup, apply=True, classify_existing=True
        )
        self.assertEqual(result["classified_granthas"], [1])
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(
                db.execute("SELECT register FROM granthas ORDER BY id").fetchall(),
                [("stotra",)],
            )
        second_backup = Path(self.directory.name) / "second-backup.sqlite"
        self.assertEqual(
            migrate(
                self.database, second_backup, apply=True, classify_existing=True
            )["status"],
            "already migrated",
        )
        self.assertFalse(second_backup.exists())

    def test_classification_can_run_with_the_schema_migration(self):
        result = migrate(
            self.database, self.backup, apply=True, classify_existing=True
        )
        self.assertEqual(result["classified_granthas"], [1])
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(
                db.execute("SELECT register FROM granthas").fetchone()[0], "stotra"
            )


if __name__ == "__main__":
    unittest.main()
