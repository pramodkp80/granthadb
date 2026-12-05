---
name: granthadb-dvaita-knowledge-base
description: "Use when auditing or expanding the GranthaDB Dvaita knowledge base, reviewing shloka/teeka/tippani records for technical Sanskrit terms, grammar, or difficult concepts, or creating source-cited inline reader help."
---

# GranthaDB Dvaita knowledge-base audit

Work as a Sanskrit-reading Dvaita Siddhānta student: read each passage closely, identify what a learner is likely to misunderstand, and explain it without flattening the author's argument into generic Vedanta. Be scholarly and conservative. This process is recurring: apply it to every incremental record addition/update and continue the full-corpus audit from its recorded checkpoint.

## Review scope

Review the complete source and reading context for each record:

- Shloka: original text, IAST/Kannada transliteration, translations, word meanings, summary, and related commentary.
- Teeka: source text, parent shloka, translation/summary, argument structure, and connected tippani.
- Tippani: source text, parent teeka and shloka, translations/summary, and argument structure.

Read the full passage, not only its word-meaning list or summary. Never silently correct corrupt text. Mark uncertain readings and keep them out of a definitive entry pending clarification.

## Identification rubric

For every reviewed record, explicitly inspect and classify candidates in these categories:

1. **Dvaita technical vocabulary:** metaphysical categories and relations; epistemology and pramāṇas; perception, inference and scriptural testimony; valid/error cognition; definitions and logical defects; debate terms; liberation, dependence and causation; school-specific senses that differ from ordinary Sanskrit.
2. **Grammar and text construction:** sandhi; samāsa and compound vigraha; vibhakti/case and its contextual function; agreement, gender/number/person; verbal form, participles and absolutives; particles, negation and scope; omitted words (adhyāhāra); syntactic ambiguity; and how a grammatical choice changes the philosophical reading.
3. **Difficult ideas and argument steps:** pūrvapakṣa/siddhānta; objection and reply; hidden premise; inference; distinctions between appearance and reality, locus and counter-positive, cause and effect, part and whole, or levels of classification; technical examples and their limits; and cross-references the passage assumes.

Do not add a common word merely because it occurs. Add an entry when a Siddhānta-specific meaning, grammatical feature, or reasoning step is necessary to understand the record. Capture inflected spellings and script variants as aliases only when verified in context.

For each candidate, record:

- term/headword and attested forms in Devanagari/IAST/Kannada where available;
- concise English and Kannada explanations;
- a passage-grounded example, explicitly labeled as source example or learner-created illustration;
- grammar/argument note and common misunderstanding to avoid;
- citations to the GranthaDB primary passage and external sources used;
- certainty and any unresolved ambiguity.

## Source and web research rules

Use sources in this order:

1. The exact shloka, teeka and tippani being explained (primary evidence).
2. Other relevant primary Dvaita works/commentaries, where the passage itself identifies them.
3. Dvaita institution or lineage publications and catalogues.
4. Peer-reviewed or university-published scholarship for historical/doctrinal context.
5. Reputable Sanskrit dictionaries and grammar references for lexical and grammatical facts.

Fetch web pages directly when research is needed. Verify that each citation supports the specific claim; retain author/title, section/page or entry, stable URL, and access date. A search-result snippet is not evidence. Separate a dictionary gloss from a Dvaita technical definition. Do not present a contested inter-school claim as settled fact. If suitable corroboration cannot be found, state that limitation instead of manufacturing a citation.

Paraphrase sources. Keep quotations short and only when needed to identify the exact passage. Mark learner-created examples as such. Avoid unexplained Sanskrit in learner-facing definitions.

## Recurring audit process

1. Read the current audit checkpoint and glossary before reviewing source text.
2. Build the review set from all current GranthaDB shloka, teeka and tippani records. Track stable record IDs, grantha, number, kind, parent and status; never use displayed sequence alone as identity.
3. Review in bounded chunks (normally 5–10 records). Preserve the source links and note every category checked, even when no candidates are found.
4. For each candidate, search the existing glossary by canonical headword, aliases and concept. Reuse/extend an existing entry rather than duplicate it.
5. Research source-dependent claims on the web and verify citations. Escalate dense, ambiguous or doctrinally contested material for expert review; never use a mechanical agent to create or judge scripture content.
6. Prepare a review report: records covered; terms/grammar/difficult points found; existing entries matched; proposed new/changed entries with citations; unresolved questions; and coverage checkpoint.
7. Update `knowledge_base/dvaita_terms.json` only with checked, cited entries. Update the audit checkpoint after the reviewed chunk so subsequent runs resume rather than repeat or skip records.
8. On every incremental DB content update, perform the same review for that unit and refresh the relevant glossary coverage before considering the update complete.

Do not claim the glossary is exhaustive until every in-scope record has been reviewed and every candidate has an outcome (included, already covered, not useful, or unresolved).

## Reader presentation

The Reader's related-term reference must expand inline in the same record card. Provide the explanation, example, grammar/reading note and source citation without requiring navigation away. Keep a separate full knowledge-base route available for browsing/search, but do not make it the only way to read a linked explanation.
