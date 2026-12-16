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
3. Word-by-word meanings and reviewed Sanskrit grammar
4. English translation and Kannada anuvada together
5. Overall summary

Empty layers are skipped. Reader section and author filters still apply to the
analytical layers; raw text remains available during recall. **Reveal Next**,
**Reveal All**, and **Reset** are independent per record. Returning to Reading
Mode restores the ordinary view. Reader PDF/DOCX exports include only selected,
displayed layers, not unrevealed answers.

Every page load starts in **Reading Mode**, even if an older saved preference
enabled active recall. Study Mode is an explicit choice for the current page.
**Mark Studied** is saved locally under
`granthadb_study_v1`, using `shloka:<id>`, `teeka:<id>`, and `tippani:<id>` keys.
The Reader's progress counts the records in the current Grantha/level/author/
section result set. It does not depend on the export-selection checkboxes.
Progress is specific to this browser and site origin, is not sent to a server,
and does not synchronize between the Flask and deployed sites. Storage failures
are shown in the toolbar. Reveal steps reset on reload; studied marks persist.

Study Mode has no external dependencies or backend. Existing glossary popovers
continue to use the site's Bootstrap bundle.

### Script-first Sanskrit and grammar

The Reader and Shloka pages provide **Devanagari | ಕನ್ನಡ | IAST** controls.
Padaccheda and anvaya remain optional text fields; existing IAST content is
transliterated at render/export time using `indic-transliteration`, not translated
or grammatically rewritten. All scripts are embedded in HTML, so switching on
Cloudflare needs no Python backend or network request. The selected script is
remembered under `granthadb_script_v1`. Reviewed explicit variants may instead be
stored as three heading blocks (`Devanagari:`, `Kannada:`, `IAST:`).

Word meanings retain their original `word`, `script_word`, and `meaning` keys.
Optional string keys are `devanagari`, `kannada`, `root`, `grammar`, `sandhi`,
`samasa`, `vigraha`, `role`, `meaning_kn`, `meaning_en`, and `source` (an HTTPS
rule citation or local Shloka URL). Grammar is **never inferred** by the display
layer. Only annotated words produce the **Sanskrit Grammar & Pada Breakdown**
section: sandhi notes with sources, a responsive pada table, and reviewed anvaya
with grammatical-role hints. It is included by default when displaying all Reader
sections and can be selected independently. Unannotated records remain readable
without empty grammar tables.

The advanced JSON textarea on each edit form supports full grammar editing.
Edit either it or the ordinary bullet meanings at a time; conflicts and malformed
JSON return an explicit input error. Legacy bullet edits and plain-text ingestion
preserve metadata for words with unchanged IAST/script identities. JSON record
updates remain explicit replacements when `word_meanings` is supplied. PDF/DOCX
exports use only the selected display script and revealed sections.

Run regression tests:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```
