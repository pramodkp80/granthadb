# GranthaDB

Flask + SQLAlchemy app (SQLite `granthadb.sqlite`) for Sanskrit/Kannada scripture study.

- Hierarchy: `Grantha → Shloka → Teeka (commentary) → Tippani (annotation on a teeka)`. Models in [models.py](../models.py).
- Run: `.venv/bin/python app.py` (http://127.0.0.1:5000). Install: `.venv/bin/pip install -r requirements.txt`.
- Text ingest: `ingest.py` + `parser.py` (only fills original/translit/english/words/summary; does NOT fill `kannada_transliteration` or `kannada_anuvada`).
- Full-column inserts: `scripts/insert_record.py` (dry-run by default, `--apply` backs up DB first).
- Never edit `granthadb.sqlite` with ad-hoc SQL; never touch `Backup/`.
- Numbers are strings and unique per parent; some granthas are zero-padded (e.g. Upadi Kandana `01`) — match the existing convention.
- Use the `GranthaDB Scribe` agent for adding shloka/teeka/tippani content.
- Book/PDF ingestion: `scripts/pdf_pages.py` (render pages) + `scripts/insert_record.py` (ordered batch JSON); progress manifests live in `.scribe/`.
- Scribe learnings (author abbreviations, conventions) persist in `memory/scribe_memory.json` via `scripts/scribe_memory.py`; entries come only from user-confirmed rulings.
- The evolving source-cited Dvaita terminology, grammar, and concepts reference is maintained in `knowledge_base/dvaita_terms.json` and surfaced inline in the Reader and record views. For every incremental shloka/teeka/tippani update, Scribe must use `.github/skills/granthadb-dvaita-knowledge-base/SKILL.md` to identify relevant existing terms and new candidates, verify explanations against Dvaita sources, and include them in the review preview. Track full-corpus coverage in `knowledge_base/audit_progress.json`; do not call the vocabulary exhaustive while the audit is in progress.
- Model tiers for Scribe work (expert / standard / lite subagents) are defined in `.github/agents/*.agent.md` `model:` fields; routing rules in the `granthadb-model-routing` skill.
