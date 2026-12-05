---
name: granthadb-insert-records
description: "Use when inserting or updating a shloka, teeka or tippani in GranthaDB: schema, parent lookup, JSON record format, dry-run/apply workflow, backups and verification."
argument-hint: "record type and parent, e.g. 'tippani on teeka 16'"
---
# Inserting records into GranthaDB

## Data model (models.py)
| Table | Parent | Unique key | Extra column |
|---|---|---|---|
| `granthas` | – | `grantha_name` | author, description |
| `shlokas` | grantha_id | (grantha_id, shloka_number) | – |
| `teekas` | shloka_id | (shloka_id, teeka_number) | `teeka_author` |
| `tippani` | teeka_id | (teeka_id, tippani_number) | `tippani_author` |

Shared content columns (all three levels): `original_text`, `transliteration`, `kannada_transliteration`, `english_translation`, `kannada_anuvada`, `word_meanings` (JSON), `overall_summary`. Numbers are **strings**.

Existing data: Sri Ramastavataravali (id 1), Tattvasankhyana (2), Upadi Kandana (3, zero-padded numbers like `01`). Teeka authors e.g. "Sri Jayateertharu"; tippani authors e.g. "Sri Raghavendra Tirtha (Rayaru)". Reuse existing author spellings exactly.

## Procedure
1. **Lookup parents**: `.venv/bin/python scripts/insert_record.py --lookup "<grantha name part>"` → shows shloka/teeka ids, numbers, authors. Pick the next free number in the same style.
2. **Write JSON** (template: [record-template.json](./record-template.json)). Include every column you have content for; omitted keys are left untouched on update.
3. **Dry run**: `.venv/bin/python scripts/insert_record.py /tmp/record.json` — prints INSERT or UPDATE. If UPDATE was unintended, change the number.
4. **Confirm** with the user, then `--apply` (auto-copies DB to `Backup/granthadb.pre-insert-<timestamp>.sqlite`).
5. **Verify**: query the row with `sqlite3 granthadb.sqlite "select ..."` or open `/shlokas/<id>` in the app.

## Alternatives
- Plain-text ingest (English-only fields): `.venv/bin/python ingest.py --file x.txt --type teeka --ref <shloka_id> --no 1 --teeka-author "..."` — does not fill Kannada columns and overwrites on duplicates; prefer `insert_record.py`.
- Web UI forms: `/granthas/<gid>/shlokas/new`, `/shlokas/<sid>/teekas/new`, `/teekas/<tid>/tippani/new` (run `.venv/bin/python app.py`).

## Pitfalls
- A duplicate number becomes an UPDATE in scripts but an error in the UI.
- `word_meanings` needs all three keys; `script_word` may be `""`.
- Use UTF-8; keep line breaks inside verses as `\n`.
