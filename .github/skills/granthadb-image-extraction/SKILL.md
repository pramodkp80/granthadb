---
name: granthadb-image-extraction
description: "Use when a shloka, teeka or tippani is supplied as an image or scanned page/screenshot and all GranthaDB fields (original script, IAST, Kannada transliteration, Kannada anuvada, English summary, word-by-word meanings) must be derived from it at the detail level of existing records."
argument-hint: "attach the image; say record type and parent (grantha/shloka/teeka)"
---
# Image → complete GranthaDB record

Requires a vision-capable model with the image attached in chat. If the image is not visible to you, say so and ask for it again or for typed text. Never guess text you cannot read.

## Steps
1. **Read** the image (OCR yourself). Produce a verbatim transcription of the source script, preserving line breaks, danda marks and verse markers (`|| N ||`). Mark unreadable characters as `[?]` and list them; ask the user to confirm doubtful letters before continuing.
2. **Identify** type and parent: run `.venv/bin/python scripts/insert_record.py --lookup "<name>"`, then pick the next free number in that parent's style (zero-padded or not). If the image itself shows a number, use it.
3. **Calibrate**: pull 1-2 existing rows of the same type from the same grantha (read-only `sqlite3 ... select`) and match their length, tone and the author spelling. Typical sizes in this DB:
   - Shloka: 4-line verse, 10-30 word entries, Kannada anuvada 200-600 chars, summary 400-600 chars.
   - Teeka: summary 200-1900 chars, anuvada 500-1400 chars; word meanings optional for long passages.
   - Tippani: short ones 5-7 words and 150-300 chars anuvada; long passages 13+ words.
4. **Derive fields** following `granthadb-content-authoring` (IAST, Kannada script, anuvada, word meanings, summary) and the conventions below.
5. **Quality pass** before preview: re-read each derived field against the transcription — no dropped or added words, diacritics correct, every word in `word_meanings` actually occurs in the text, Kannada anuvada has no English leakage, Kannada transliteration has correct conjuncts/anusvara.
6. **Preview** a compact table: transcription (with `[?]`), IAST, Kannada transliteration, anuvada, summary, word count, number, parent, author. State that translations/meanings are AI-drafted from the image.
7. After confirmation follow `granthadb-insert-records` (JSON in /tmp → dry run → `--apply` → verify → delete temp files).

## Conventions observed in existing data (follow them)
- `english_translation` is **always left empty**. The English rendering goes in `overall_summary` (faithful English meaning, then for teeka/tippani a short explanation of the point; light markdown such as **bold** is acceptable).
- `word_meanings[].script_word`: the source-script word; add the Kannada form after ` / ` when source is Devanagari (e.g. `लक्ष्मीपतेः / ಲಕ್ಷ್ಮೀಪತೇಃ`).
- `word_meanings[].meaning`: English, followed by ` / ` and the Kannada meaning.
- `kannada_transliteration`: fill for every record (the Sanskrit text in Kannada script); for Kannada-script source it equals `original_text`.
- `kannada_anuvada`: always filled, Kannada prose; may use parentheses to gloss terms (e.g. `ಅಂತರ್ಯಾಮಿ`).
- Teeka/tippani `original_text` is often long prose; keep it complete, do not truncate.
- Long passages (>1000 chars) may have word meanings limited to key terms; ask the user if they want exhaustive coverage.

## Multi-record images
If an image holds several verses/commentary paragraphs, split into separate records, show the split first, and process one at a time (or one JSON per record) with a single confirmation per batch.
