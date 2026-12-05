---
name: granthadb-content-authoring
description: "Use when preparing shloka, teeka or tippani text for GranthaDB: transliteration (IAST), Kannada transliteration, Kannada anuvada, English translation, word-by-word meanings and summary formatting rules."
---
# Authoring content for GranthaDB fields

| Field | Content rule |
|---|---|
| `original_text` | Source script exactly as given (Devanagari or Kannada), keep danda/verse numbers `\|\| N \|\|`, one pada per line (`\n`). |
| `transliteration` | IAST with diacritics (ā ī ū ṛ ṃ ḥ ś ṣ ṭ ḍ ṇ), same line breaks as original. |
| `kannada_transliteration` | Sanskrit text written in Kannada script; for Kannada source text this equals the original. |
| `english_translation` | Existing records leave this empty; put the English rendering in `overall_summary` unless the user asks otherwise. |
| `kannada_anuvada` | Kannada prose translation, natural and faithful; no commentary added. |
| `word_meanings` | List of `{word (IAST), script_word (Kannada/Devanagari), meaning (English / Kannada)}` in text order; compounds may be hyphenated (`Pranata-jana`). |
| `overall_summary` | English meaning of the passage (faithful), plus for teeka/tippani the point being made; no wrapping quotes. Length per existing records in the same grantha. |
| `*_author` | Exact existing spelling (check `--lookup` or distinct values in the DB). |

## Rules
- Do not alter or complete the source text; if it looks corrupted, flag it and ask.
- Report any field you generate (translation, anuvada, word meanings) as AI-drafted for the user's review before applying.
- Leave a field empty rather than fabricate it.
- Teeka = commentary on a shloka; Tippani = annotation on a *teeka* (needs `teeka_id`, not shloka id).
- Plain-text headings the parser understands: `Title Translation`, `Shloka Transliteration`, `English Translation`, `Word-by-Word Meaning` (`• Word (script): meaning`), `Overall Summary Meaning`.

For image input see `granthadb-image-extraction`.
