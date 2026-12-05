---
name: granthadb-model-routing
description: "Use when deciding which LLM tier (expert, standard, lite) should handle a GranthaDB step, to cut tokens and cost without lowering quality: classifying task complexity, delegating to the Scribe expert or lite subagents, escalation rules and keeping context small."
---
# Model routing for GranthaDB work

Principle: **quality of scripture content is never traded for cost.** Save money only on steps that are mechanical or verifiable by a script. If unsure which tier a step needs, use the higher one.

Models are set in the agent files' `model:` frontmatter (first available is used). Edit them there to match your account; do not hard-code model names elsewhere.

| Tier | Agent | Use for |
|---|---|---|
| Expert | `GranthaDB Scribe Expert` (strong vision model, high reasoning) | Reading page images / scans, transcription of Devanagari/Kannada, classifying shloka vs teeka vs tippani, author/parent decisions, Kannada anuvada, English summary, word-by-word meanings, quality review of drafts, anything ambiguous or flagged `[?]` |
| Standard | `GranthaDB Scribe` (orchestrator, the main agent) | Talking to the user, previews and confirmations, deciding routing, applying memory, IAST ↔ Kannada transliteration of clean text, assembling JSON from approved fields |
| Lite | `GranthaDB Scribe Lite` (small, cheap model) | Mechanical steps: `--lookup`, next-free-number, `pdf_pages.py info/render`, building/validating JSON from already-approved fields, dry-run and `--apply` of an already-approved record, post-apply verification, manifest/memory bookkeeping, cleanup, progress reports |

## Complexity rubric (score the unit before choosing)
Raise to Expert if ANY applies: scanned/handwritten/low-quality page; dense conjuncts, rare diacritics or mixed scripts; commentary prose longer than ~1000 chars; unclear kind, author or parent; abbreviation not in memory; a prior attempt had a failed quality check; the user flagged the work as critical.
Standard is enough for: clean printed, short verse (≤4 lines) with an author and parent already confirmed, when only transliteration/JSON assembly is needed.
Never use Lite for anything that creates or judges Sanskrit/Kannada content or resolves an ambiguity.

## Workflow per unit (book or single record)
1. Lite: lookup parent + next number, render page(s) at the lowest DPI that stays legible (110 for clean print, 150-200 for dense/scanned; crop to the unit when possible).
2. Expert: transcribe + classify + derive all fields + self quality pass. Returns a compact JSON record and a list of doubts, not prose.
3. Standard (orchestrator): present preview, ask the user the doubts, record confirmations/learnings to memory.
4. Lite: write JSON, dry-run, then (after user approval or approved autonomous mode) `--apply`, verify, update manifest.
Routine confirm-each loops keep the expert call to one per unit.

## Quality gates that justify a cheaper model
- Lite output is always machine-verified: `insert_record.py` dry-run and re-reading the DB row; mismatch → escalate and report.
- Expert's draft is compared against the transcription; if the quality pass fails twice, stop and ask the user.
- Spot-check: in autonomous mode, the orchestrator re-reads every 10th stored record against its page image (Expert) and reports discrepancies.

## Token optimisation
- Pass subagents only what they need: page numbers/image paths, parent ids, conventions summary, relevant memory lines, one sample existing record. Do not paste the whole manifest or earlier units.
- Take sample records with `sqlite3` selecting only the needed columns, truncated (`substr`).
- Process in chunks of 5-10 pages; summarise each finished chunk into the manifest and drop its content.
- Ask the expert for structured output (JSON + doubts list); no restating of the source.
- Reuse stored memory instead of re-deriving conventions, and do not re-render pages already transcribed.

## Escalation and de-escalation
- Any Lite or Standard step that errors, finds a mismatch, or feels uncertain → hand to the next tier up; never retry blindly on the same tier more than once.
- After three consecutive clean Expert units on the same simple layout, the orchestrator may do the transliteration-only substeps itself, but transcription, anuvada and meanings stay with the Expert.
- Tell the user, in one line, which tier handled each unit when reporting progress, and save routing rulings the user gives via `scribe_memory.py add-note --category routing`.
