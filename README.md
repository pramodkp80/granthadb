# GranthaDB

Local scripture study and editing:

```sh
.venv/bin/python app.py
```

Build the public, read-only Cloudflare Pages site:

```sh
.venv/bin/python export_static.py
.venv/bin/python -m http.server 8080 --directory dist
```

Deploy `dist/`; SQLite and `Backup/` remain ignored and are not public assets.

## Applied Sanskrit Workbench — Phase 1

Before using the updated models with an older database, preview and apply the
backup-first migration:

```sh
.venv/bin/python migrate_phase1.py
.venv/bin/python migrate_phase1.py --apply
```

The apply command creates `Backup/granthadb_pre_phase1.sqlite` before adding
nullable `padaccheda` and `anvaya` text columns to shlokas, teekas, and tippanis.
It checks integrity and unchanged row counts. Re-running an already-completed
migration does nothing. An existing backup is never overwritten; use `--backup`
with a fresh path if migrating a different or partially migrated database.

Both fields are optional in the editing forms and JSON record workflow
(`scripts/insert_record.py`). Plain-text ingestion accepts separate `Padaccheda`
and `Anvaya` heading blocks. Omitting those blocks preserves existing enrichment.
Use reviewed source text; bracket editorial supplies in anvaya rather than
presenting them as source words.

### Study Mode

On a Shloka page or the Reader, enable **Study Mode** to start with raw text.
Each record reveals its available analytical layers in this order:

1. Padaccheda
2. Anvaya
3. Word-by-word meanings
4. English translation and Kannada anuvada together
5. Overall summary

Empty layers are skipped. Reader section and author filters still apply to the
analytical layers; raw text remains available during recall. **Reveal Next**,
**Reveal All**, and **Reset** are independent per record. Returning to Reading
Mode restores the ordinary view. Reader PDF/DOCX exports include only selected,
displayed layers, not unrevealed answers.

**Mark Studied** and the mode preference are saved locally under
`granthadb_study_v1`, using `shloka:<id>`, `teeka:<id>`, and `tippani:<id>` keys.
The Reader's progress counts the records in the current Grantha/level/author/
section result set. It does not depend on the export-selection checkboxes.
Progress is specific to this browser and site origin, is not sent to a server,
and does not synchronize between the Flask and deployed sites. Storage failures
are shown in the toolbar. Reveal steps reset on reload; studied marks persist.

Study Mode has no external dependencies or backend. Existing glossary popovers
continue to use the site's Bootstrap bundle.

Run regression tests:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```
