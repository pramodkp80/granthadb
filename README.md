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

### Compact study panels

Each record keeps its source-text header and script controls above three tabs:
**Meaning & Anvaya**, **Sandhi (count)**, and **Word Grammar (count)**.
Meaning sections use two columns on desktop; sandhi notes use a two-column grid.
The four-column grammar table has a bounded desktop scroll area for more than
12 rows. All layouts stack at phone widths. **Expand All** displays every selected
section and removes the table's scroll limit. Tabs support arrow keys, Home, and
End, and do not change Reader filters or export selection.

Active Recall temporarily removes the tab bar and progressively reveals the
selected layers without blank placeholders. Reading Mode restores the tabbed
view. Browser printing exposes every selected/revealed panel, regardless of the
active tab; unrevealed answers remain hidden. Reader PDF/DOCX export likewise
includes all selected/revealed sections, not only the active tab.

Run regression tests:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```

### Phase 2 grammar rulebook

`knowledge_base/sanskrit_patterns.json` contains 26 bilingual reading patterns
with primary Aṣṭādhyāyī references and explicitly labeled examples. `/grammar`
supports client-side search and category filtering, including shareable `?q=`
and `?category=` URLs. The same page and `data/sanskrit_patterns.json` are exported
to `dist/`; no backend is needed for filtering or popovers.

Word entries may include `pattern_ids: ["namah_caturthi"]`. For a legacy `sandhi`
string, use `sandhi_pattern_ids: ["visarga_satva"]`. Alternatively, add individual
`sandhi_notes: [{"text": "...", "pattern_ids": ["yan_sandhi"], "source": "https://..."}]`.
Do not duplicate a legacy note in the new list. The visarga-repha pattern covers
the applicable ru-to-r alternation (8.2.66) and its visarga realization before
khar sounds or pause (8.3.15); it is not an unrestricted conversion of every
visarga. Unknown IDs, duplicates, malformed lists, and unsafe source URLs are rejected by the editor and insertion workflow.
Rule badges in the Sandhi and Word Grammar tabs share the existing lazy popover
controller, with English/Kannada explanations and sources. Empty ID lists mean
that none of these 26 patterns has been linked, not that a word lacks grammar.

The causal-ablative entry distinguishes the instrumental of cause in 2.3.23
from the qualified optional ablative in 2.3.25. It does not treat every `-tvāt`
as an automatically valid argument.

### Phase 3 roots and practice

The shared read-only `workbench_index.py` scans the current SQLAlchemy corpus
without changing the schema. `/grammar` shows per-pattern occurrence counts and
record links; `/roots` lists only explicitly annotated roots and provides
client-side text/Grantha filters plus script switching. Root cells in the Word
Grammar table link to the corresponding filtered occurrence list. Static export
includes the same data in `data/dhatu_index.json`.

`/practice` loads `data/practice_deck.json` (served from the current corpus in
Flask and generated as a static JSON file for Pages). Filtering, flips, review
ratings, scheduling, and session stats run in vanilla client-side JavaScript.
Progress is private to the browser under `granthadb_practice_v1`; Again schedules
a short retry, and Good/Easy use increasing review intervals. Space flips and
1/2/3 rate when focus is not in an interactive control. The deck is assembled
from current word annotations, linked sandhi notes, and nonempty
Padaccheda/Anvaya fields; missing enrichment is skipped rather than guessed.

`phase2-tattvasankhyana-preview.json` is a **review-only draft**, not insertion
input: its `records` array must be reviewed and separately approved before any
apply. It preserves existing base word entries, flags uncertain compound scope
and ellipsis, and does not invent causal `-tvāt` where the source has `-tvena`.

The prepared Grantha 1 backfill, `tmp/phase2-ramastava-pattern-backfill.json`,
contains only word metadata for the existing 23 + 30 approved entries. Its
dry-run leaves SQLite unchanged. Apply separately using the normal backup-first
workflow, then rebuild and restart Flask:

```sh
.venv/bin/python scripts/insert_record.py tmp/phase2-ramastava-pattern-backfill.json
.venv/bin/python scripts/insert_record.py tmp/phase2-ramastava-pattern-backfill.json --apply
.venv/bin/python export_static.py
```

Until that apply, the live pilots retain their existing annotations without rule
badges; the rulebook and support for linked annotations are already available.
This backfill does not authorize applying the Tattvasaṅkhyāna draft.
# Phase 4 metadata and Vedic text presentation

Optional `Grantha.register` and `Teeka`/`Tippani.discourse_role` fields are
added with the backup-first migration:

```sh
.venv/bin/python migrate_phase4.py
.venv/bin/python migrate_phase4.py --apply
```

The optional `--classify-existing` switch assigns the requested starter
registers to Grantha IDs 1–3 only when their register is blank. Forms, ingest
CLI flags (`--register` and `--discourse-role`), and JSON record imports accept
the supported metadata values. The register filter, commentary role badges,
and Veda Saṁhitāpāṭha/Padapāṭha comparison are shared between Flask and the
static export.
