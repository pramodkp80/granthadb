"""
GranthaDB Text Parser
=====================
Parses a structured shloka text block (copy-pasted from the study
document) into a clean Python dict ready for DB insertion.

Expected block format (section headers are flexible):
────────────────────────────────────────────────────
Title Translation
<Sanskrit title line>
Transliteration: <transliteration line>
Meaning: <meaning of title>

Shloka Transliteration
<line1>
<line2>
...

English Translation
<full English meaning of the shloka verse>

Padaccheda (optional)
<sandhi-split text>

Anvaya (optional)
<prose word order>

Word-by-Word Meaning
• Word (script): meaning text
• Word (script): meaning text
...

Overall Summary Meaning
"<paragraph text>"
────────────────────────────────────────────────────
"""

import re
from typing import Any


# ── Section header patterns ──────────────────────────────────────────────────
_SEC_TITLE    = re.compile(r"title\s+translation", re.I)
_SEC_SHLOKA   = re.compile(r"shloka\s+transliteration", re.I)
_SEC_ENGLISH  = re.compile(r"english\s+translation", re.I)
_SEC_WORDWORD = re.compile(r"word.by.word\s+meaning", re.I)
_SEC_SUMMARY  = re.compile(r"overall\s+summary\s+meaning", re.I)
_SEC_PADACCHEDA = re.compile(r"^padaccheda(?:\s*\(sandhi split\))?\s*:?\s*$", re.I)
_SEC_ANVAYA = re.compile(r"^anvaya(?:\s*\(prose (?:word )?order\))?\s*:?\s*$", re.I)

# ── Title-block sub-patterns ─────────────────────────────────────────────────
_TRANSLIT_LINE = re.compile(r"^transliteration\s*[:：]\s*(.+)$", re.I)
_MEANING_LINE  = re.compile(r"^meaning\s*[:：]\s*(.+)$", re.I)

# ── Word-by-word bullet pattern ──────────────────────────────────────────────
# Matches lines like:  • Namah (ನಮಸ್): Salutations / Bowing down
#                      - Namah (ನಮಸ್): Salutations
#                        Namah (ನಮಸ್): Salutations
_WORD_LINE = re.compile(
    r"^[\s•\-*]+"               # leading bullet / whitespace
    r"(?P<word>[^\(]+?)"        # romanised word
    r"\s*\((?P<script>[^)]+)\)" # (script word)
    r"\s*[:：]\s*"
    r"(?P<meaning>.+)$"
)


def _split_sections(text: str) -> dict[str, list[str]]:
    """
    Walk through lines and assign each to a section bucket.
    Returns dict with keys: 'title', 'shloka', 'wordword', 'summary'.
    """
    buckets: dict[str, list[str]] = {
        "title": [], "shloka": [], "english": [], "wordword": [], "summary": [],
        "padaccheda": [], "anvaya": [],
    }
    current = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _SEC_PADACCHEDA.fullmatch(line):
            current = "padaccheda"
            continue
        if _SEC_ANVAYA.fullmatch(line):
            current = "anvaya"
            continue
        if _SEC_TITLE.search(line):
            current = "title"
            continue
        if _SEC_SHLOKA.search(line):
            current = "shloka"
            continue
        if _SEC_ENGLISH.search(line):
            current = "english"
            continue
        if _SEC_WORDWORD.search(line):
            current = "wordword"
            continue
        if _SEC_SUMMARY.search(line):
            current = "summary"
            continue
        if current:
            buckets[current].append(raw)

    return buckets


def _parse_title_block(lines: list[str]) -> dict[str, str]:
    """Extract original Sanskrit, transliteration and title meaning."""
    result = {"original_title": "", "title_transliteration": "", "title_meaning": ""}
    original_candidates = []
    for line in lines:
        m_t = _TRANSLIT_LINE.match(line.strip())
        m_m = _MEANING_LINE.match(line.strip())
        if m_t:
            result["title_transliteration"] = m_t.group(1).strip()
        elif m_m:
            result["title_meaning"] = m_m.group(1).strip()
        elif line.strip():
            original_candidates.append(line.strip())
    result["original_title"] = " ".join(original_candidates)
    return result


def _parse_shloka_block(lines: list[str]) -> dict[str, str]:
    """
    Separate Devanagari/original lines from IAST transliteration lines.
    Heuristic: lines with mostly ASCII are transliteration; others are original.
    """
    original_lines, translit_lines = [], []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        ascii_ratio = sum(1 for c in s if ord(c) < 128) / max(len(s), 1)
        if ascii_ratio > 0.75:
            translit_lines.append(s)
        else:
            original_lines.append(s)
    return {
        "original_text":   "\n".join(original_lines),
        "transliteration": "\n".join(translit_lines),
    }


def _parse_word_meanings(lines: list[str]) -> list[dict[str, str]]:
    """Parse bullet lines into a list of word-meaning dicts."""
    results = []
    for line in lines:
        m = _WORD_LINE.match(line)
        if m:
            results.append({
                "word":       m.group("word").strip(),
                "script_word": m.group("script").strip(),
                "meaning":    m.group("meaning").strip(),
            })
        else:
            # Fallback: plain  "Word: meaning"  without script part
            s = line.strip().lstrip("•-* ")
            if ":" in s:
                w, _, mean = s.partition(":")
                results.append({
                    "word": w.strip(),
                    "script_word": "",
                    "meaning": mean.strip(),
                })
    return results


def _parse_summary(lines: list[str]) -> str:
    """Join summary lines, strip surrounding quotes."""
    text = " ".join(l.strip() for l in lines if l.strip())
    return text.strip('"').strip("'").strip()


def parse_shloka_block(text: str) -> dict[str, Any]:
    """
    Main entry-point.
    Returns a dict with keys:
        grantha_name, shloka_number,
        original_text, transliteration,
        english_translation, word_meanings (list), overall_summary;
        padaccheda and anvaya only when their optional blocks are supplied
    """
    buckets = _split_sections(text)

    title_info  = _parse_title_block(buckets["title"])
    shloka_info = _parse_shloka_block(buckets["shloka"])
    eng_translation = " ".join(l.strip() for l in buckets["english"] if l.strip())
    words       = _parse_word_meanings(buckets["wordword"])
    summary     = _parse_summary(buckets["summary"])

    # Derive grantha name from title_meaning if present
    grantha_name = title_info.get("title_meaning", "").strip() or "Unknown Grantha"

    # Shloka number: look for || N || or || N.M || pattern in transliteration
    shloka_number = "1"
    num_match = re.search(r"\|\|\s*(\d+(?:\.\d+)?)\s*\|\|", shloka_info["transliteration"])
    if num_match:
        shloka_number = num_match.group(1)
    else:
        # Also check original text
        num_match2 = re.search(r"\|\|\s*(\d+(?:\.\d+)?)\s*\|\|", shloka_info["original_text"])
        if num_match2:
            shloka_number = num_match2.group(1)

    return {
        "grantha_name":        grantha_name,
        "shloka_number":       shloka_number,
        "original_text":       shloka_info["original_text"],
        "transliteration":     shloka_info["transliteration"],
        "english_translation": eng_translation,
        "word_meanings":       words,
        "overall_summary":     summary,
        **{
            field: "\n".join(buckets[field]).strip()
            for field in ("padaccheda", "anvaya") if buckets[field]
        },
        # extras (not stored as separate columns but useful for display)
        "_original_title":     title_info["original_title"],
        "_title_translit":     title_info["title_transliteration"],
    }
