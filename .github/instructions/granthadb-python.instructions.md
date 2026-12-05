---
description: "Use when editing GranthaDB Python code (models, app routes, parser, ingest) or the database schema."
applyTo: "*.py"
---
- Keep `models.py` the single source of truth; Shloka, Teeka and Tippani share the same content columns, so keep `app.py`, `ingest.py` and `scripts/insert_record.py` in sync when adding a column.
- `word_meanings` is a JSON list of `{word, script_word, meaning}`; textarea format is `• Word (script): meaning` (see `text_to_words` in app.py).
- No schema migrations exist: SQLite `create_all` won't alter tables. Back up first and ask before schema changes.
