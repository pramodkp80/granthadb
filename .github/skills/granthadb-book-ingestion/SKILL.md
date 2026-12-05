---
name: granthadb-book-ingestion
description: "Use when the user supplies a PDF or scanned book and wants the whole work read page by page, classified into shloka / teeka / tippani with authors, and stored in GranthaDB in order, with per-record human confirmation or an approved autonomous mode."
argument-hint: "path to the PDF, grantha name, page range (optional), mode: confirm-each | batch | autonomous"
---
# Book (PDF) → GranthaDB, in order

Builds on `granthadb-image-extraction` (field derivation), `granthadb-content-authoring` (field rules) and `granthadb-insert-records` (write workflow). Read those first.

## Tools
- `.venv/bin/python scripts/pdf_pages.py info|text|render <pdf> [first] [last] [--out DIR]` — page count, embedded text, or PNG pages to view as images. Prefer `render` and read the image; use `text` only to cross-check, since embedded Devanagari/Kannada text is often mis-encoded.
- `.venv/bin/python scripts/insert_record.py file.json [--apply] [--insert-only]` — accepts a JSON **list** applied in order; parents can be given by name (`grantha` + `shloka_number` [+ `teeka_number`]) so records created earlier in the same batch resolve. All-or-nothing per file; one backup per `--apply`.
- `.venv/bin/python scripts/scribe_memory.py resolve|add-author|add-note|list` — persistent learnings in `memory/scribe_memory.json` (author abbreviations such as `Sa.Ti`, layout/numbering/OCR notes).
- Progress file: `.scribe/<book-slug>.manifest.json` (git-ignored, resumable across sessions).

## Ground rules: ask, never assume
This is sacred work. Whenever anything is uncertain, **stop and ask the user** with a specific question and the options you see: author or abbreviation not in memory or ambiguous, kind (shloka/teeka/tippani), which teeka or shloka a note belongs to, numbering, unreadable text, a layout you haven't seen. Do not infer from similarity, from the position on the page alone, or from knowledge of the work. A confident-looking guess is a defect; a question is not.

## Memory (learn and remember)
- **Start of every session/book**: run `scribe_memory.py list --book "<grantha>"` and read it. Treat entries as the user's own confirmed rulings.
- **Author abbreviations** (e.g. `Sa.Ti` = Sri Satyadharma Teertharu, tippani): `resolve` each abbreviation found in the PDF. Match found with the right role/book → use it and mention it in the preview. `NO MATCH`, role/book mismatch, or several candidates → ask. Canonical spelling must match the DB author spelling exactly (check existing DB values).
- **Save only what the user states or confirms** (`add-author`, `add-note` with `--source`); quote their wording. Right after the user answers a question, save the learning before continuing, and tell them what was saved. If `add-author` reports CONFLICT, ask which is right; never overwrite silently.
- Also note confirmed conventions: numbering style, how sections are marked, page header/footer patterns, recurring OCR confusions and their corrections.
- Never save guesses, and never delete or edit memory entries except at the user's request (edit the JSON only then).

## Starting at a given place
The user may say e.g. "start from page 188 with Sathyadharma Teertha's tippani". Then:
1. Do not re-run the full survey unless no manifest/conventions exist for this book; load the manifest and memory instead (if there are none, do a brief survey of only the front matter and conventions and confirm).
2. Render page 188 and the preceding page (to catch a unit that began earlier). Identify the first unit on page 188 and the author named (resolve via memory; `Sa.Ti` etc.). If the unit at that spot differs from what the user described, or the parent shloka/teeka cannot be determined with certainty, **ask**.
3. Resolve the parent with `--lookup` (e.g. which shloka and teeka this tippani belongs to, and the next free tippani number). Show where you are starting, the parent, number and author for confirmation, then proceed in book order from there. Units before the start page are neither read nor modified.
4. Record the starting point in the manifest (`"start_page":188`, `"start_note":"<user's wording>"`).

## Phase 1 — Survey (read-only)
1. `info` the PDF. Render and view the front matter, table of contents and a few sample pages in the body.
2. Establish and **show the user for confirmation**: grantha name and author, structure (verse → commentary → annotation layout, numbering scheme, zero-padding), commentary authors (teeka and tippani authors, exact spellings; match existing DB spellings via `--lookup`), script(s) used, and how headers, footers and footnote markers are to be ignored.
3. Write the manifest: `{"pdf","grantha","mode","conventions":{...},"units":[]}`.

## Phase 2 — Classification pass
Walk pages in order. List units in reading order: `{"page","kind":"shloka|teeka|tippani","number","parent_ref","author","status":"pending"}`.

Cues: numbered verse with `|| N ||` and metre lines → shloka; prose explaining a verse, often headed by the commentator's name or a pratika (quoted opening words) → teeka; smaller-type notes on a commentary, or headings naming a later commentator → tippani. The author comes only from headings, colophons or the TOC, never from memory. When kind, author, or the parent teeka is ambiguous, set `"status":"needs-user"` and ask; do not guess. Units spanning pages are stitched, noting the page range.

Show the unit table (counts per kind, authors, numbering gaps or duplicates, estimated total) and get approval before extraction.

## Phase 3 — Extraction and storage, strictly in book order
Order: shloka N → its teekas → their tippanis → shloka N+1. Never store a child before its parent exists. For each unit:
1. Render/view its page(s); transcribe verbatim, `[?]` for unreadable characters.
2. Derive all fields per `granthadb-image-extraction` and run its quality pass.
3. Build the JSON record (natural-key parent), dry-run, then act per mode:
   - **confirm-each** (default): show preview and dry-run output; wait for approval, edits, or skip. Apply only the approved record.
   - **batch**: one shloka with its teekas and tippanis as a single JSON list; one confirmation per group.
   - **autonomous**: only if the user explicitly says so in this conversation (e.g. "approve autonomous run"). Apply with `--insert-only` after a clean dry-run and quality pass, one record or group at a time. **Stop and ask** on any `[?]`, `needs-user`, duplicate number, parent not found, number gap, author outside the confirmed list, or script error. Print a one-line progress log per record. The user can revoke autonomy at any time.
4. After `--apply`, verify (row exists, word count, ids), mark the unit `"status":"stored","id":N` in the manifest with the backup filename, and continue.
5. Never overwrite an existing record in autonomous mode; updates need explicit per-record confirmation.

## Model routing
Follow `granthadb-model-routing` for every unit: Lite for lookup/render/dry-run/apply/verify/bookkeeping, Expert for transcription, classification and all derived fields, orchestrator for user dialogue. Report the tier used per unit in progress lines.

## Resuming and reporting
On start, read the manifest and continue from the first non-stored unit. Finally report: units stored per kind, skipped, awaiting user input, backup files, remaining pages. Remove `/tmp` renders at the end; keep the manifest.

## Scale guidance
Work in chunks of 5-10 pages, keep only the current chunk in context, and rely on the manifest for state. Give the user the unit count after Phase 2 so they can pick a mode and page range.
