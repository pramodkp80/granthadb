"""Script display and optional grammar metadata shared by Flask and export."""

import json
import re
from functools import lru_cache
from pathlib import Path

from indic_transliteration import sanscript

GRAMMAR_LABEL = "Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)"
GRAMMAR_FIELDS = (
    "devanagari", "kannada", "root", "grammar", "sandhi", "samasa",
    "vigraha", "role", "meaning_kn", "meaning_en", "source",
)
ANALYSIS_FIELDS = ("root", "grammar", "sandhi", "samasa", "vigraha", "role")
PATTERNS_PATH = Path(__file__).resolve().parent / "knowledge_base" / "sanskrit_patterns.json"
SCRIPTS = {
    "devanagari": sanscript.DEVANAGARI,
    "kannada": sanscript.KANNADA,
    "iast": sanscript.IAST,
}


@lru_cache(maxsize=4096)
def script_variants(text: str) -> dict[str, str]:
    """Transliterate reviewed Sanskrit text, never translate or infer grammar."""
    if not text:
        return {}
    # Explicit script blocks allow reviewed forms to override transliteration.
    blocks = re.split(r"(?m)^(Devanagari|Kannada|IAST):\s*\n", text)
    if len(blocks) > 1:
        if len(blocks) != 7:
            raise ValueError("Use exactly one block for each of Devanagari, Kannada, and IAST.")
        variants = {
            blocks[index].lower(): blocks[index + 1].strip()
            for index in range(1, len(blocks), 2)
        }
        if set(variants) != set(SCRIPTS) or not all(variants.values()):
            raise ValueError("Script blocks must include Devanagari, Kannada, and IAST.")
        return variants
    source = (
        sanscript.DEVANAGARI if re.search(r"[\u0900-\u097f]", text)
        else sanscript.KANNADA if re.search(r"[\u0c80-\u0cff]", text)
        else sanscript.IAST
    )
    # Capitalized IAST at sentence starts is not a different Sanskrit phoneme.
    original = text if source != sanscript.IAST else text.lower()
    return {
        name: text if scheme == source else sanscript.transliterate(original, source, scheme)
        for name, scheme in SCRIPTS.items()
    }


def word_scripts(word: dict) -> dict[str, str]:
    source = word.get("devanagari") or word.get("kannada") or word.get("script_word") or word.get("word", "")
    variants = dict(script_variants(source))
    for name in SCRIPTS:
        value = word.get("word" if name == "iast" else name)
        if value:
            variants[name] = value
    return variants


@lru_cache(maxsize=4096)
def annotation_scripts(text: str) -> dict[str, str]:
    """Switch Indic fragments without transliterating English teaching notes."""
    if not text:
        return {}
    variants = {}
    for name in SCRIPTS:
        converted = re.sub(
            r"[\u0900-\u097f\u0c80-\u0cff]+",
            lambda match: script_variants(match.group())[name],
            text,
        )
        # A bilingual root such as अस्मद् (ಅಸ್ಮದ್) becomes one displayed root.
        converted = re.sub(r"([^()\n]+)\s+\(([^()\n]+)\)", lambda match:
                           match[1].strip() if match[1].strip() == match[2].strip()
                           else match[0], converted)
        parts = list(dict.fromkeys(part.strip() for part in converted.split(" · ")))
        variants[name] = " · ".join(parts)
    return variants


def grammar_words(words: list) -> list:
    return [word for word in words if any(word.get(field) for field in
            (*ANALYSIS_FIELDS, "pattern_ids", "sandhi_notes"))]


@lru_cache(maxsize=1)
def load_sanskrit_patterns() -> list:
    """Load the curated rulebook, failing explicitly on invalid references/data."""
    patterns = json.loads(PATTERNS_PATH.read_text(encoding="utf-8"))
    if not isinstance(patterns, list):
        raise ValueError("Sanskrit patterns must be a list.")
    seen = set()
    for pattern in patterns:
        if not isinstance(pattern, dict):
            raise ValueError("Each Sanskrit pattern must be an object.")
        for field in ("id", "name_sa", "name_kn", "name_en", "sutra",
                      "category", "explanation_en", "explanation_kn"):
            if not isinstance(pattern.get(field), str) or not pattern[field].strip():
                raise ValueError(f"Sanskrit pattern requires nonempty {field}.")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", pattern["id"]) or pattern["id"] in seen:
            raise ValueError(f"Invalid or duplicate Sanskrit pattern id: {pattern['id']}")
        seen.add(pattern["id"])
        if pattern["category"] not in {"sandhi", "vibhakti", "pratyaya", "samasa"}:
            raise ValueError(f"Unknown pattern category: {pattern['category']}")
        examples = pattern.get("examples")
        if not isinstance(examples, list) or not 1 <= len(examples) <= 2:
            raise ValueError(f"{pattern['id']} needs one or two examples.")
        for example in examples:
            if not isinstance(example, dict) or not all(
                isinstance(example.get(key), str) and example[key].strip()
                for key in ("text", "note_en", "note_kn")
            ):
                raise ValueError(f"Invalid example in {pattern['id']}.")
        sources = pattern.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValueError(f"{pattern['id']} needs primary sources.")
        for source in sources:
            if (not isinstance(source, dict) or not isinstance(source.get("title"), str)
                    or not isinstance(source.get("url"), str)
                    or not source["url"].startswith("https://")):
                raise ValueError(f"Invalid source in {pattern['id']}.")
    return patterns


def pattern_rules(ids: list) -> list:
    by_id = {pattern["id"]: pattern for pattern in load_sanskrit_patterns()}
    if (not isinstance(ids, list) or any(not isinstance(key, str) for key in ids)
            or len(ids) != len(set(ids)) or any(key not in by_id for key in ids)):
        raise ValueError("pattern_ids must be a unique list of known Sanskrit pattern IDs.")
    return [by_id[key] for key in ids]


def sandhi_notes(words: list) -> list:
    """Keep legacy sandhi strings alongside optional individually linked notes."""
    notes = []
    for word in words:
        if word.get("sandhi"):
            notes.append({"text": word["sandhi"], "source": word.get("source", ""),
                          "pattern_ids": word.get("sandhi_pattern_ids", [])})
        notes.extend(word.get("sandhi_notes", []))
    return notes


def validate_words(words: object) -> list:
    if not isinstance(words, list):
        raise ValueError("Word meanings JSON must be a list of objects.")
    for index, word in enumerate(words, 1):
        if not isinstance(word, dict):
            raise ValueError(f"Word {index} must be an object.")
        for field in ("word", "script_word", "meaning"):
            if not isinstance(word.get(field), str):
                raise ValueError(f"Word {index}: {field} must be a string.")
        for field in GRAMMAR_FIELDS:
            if field in word and not isinstance(word[field], str):
                raise ValueError(f"Word {index}: optional {field} must be a string.")
        if word.get("source") and not word["source"].startswith(("https://", "/shlokas/")):
            raise ValueError(f"Word {index}: source must be an HTTPS or Shloka URL.")
        for field in ("pattern_ids", "sandhi_pattern_ids"):
            if field in word:
                pattern_rules(word[field])
        notes = word.get("sandhi_notes", [])
        if not isinstance(notes, list):
            raise ValueError(f"Word {index}: sandhi_notes must be a list.")
        for note in notes:
            if not isinstance(note, dict) or not isinstance(note.get("text"), str) or not note["text"].strip():
                raise ValueError(f"Word {index}: each sandhi note needs text.")
            pattern_rules(note.get("pattern_ids", []))
            if "source" in note and (
                not isinstance(note["source"], str) or
                not note["source"].startswith(("https://", "/shlokas/"))
            ):
                raise ValueError(f"Word {index}: invalid sandhi note source.")
    return words


def merge_word_metadata(parsed: list, existing: list) -> list:
    """Legacy bullet edits retain annotations for unchanged word identities."""
    by_identity = {
        (word.get("word", "").casefold(), word.get("script_word", "")): word
        for word in existing
    }
    return [
        {**by_identity.get((word["word"].casefold(), word["script_word"]), {}), **word}
        for word in parsed
    ]


def edited_words(form, existing: list, parse_bullets) -> list:
    structured = form.get("word_meanings_json")
    if structured is not None and structured.strip():
        try:
            parsed = validate_words(json.loads(structured))
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid word meanings JSON: {error.msg}") from error
        if parsed != existing:
            if ("word_meanings_text" in form and
                    parse_bullets(form["word_meanings_text"]) != [
                        {field: word.get(field, "") for field in ("word", "script_word", "meaning")}
                        for word in existing
                    ]):
                raise ValueError("Edit either the bullet meanings or the grammar JSON, not both at once.")
            return parsed
    if "word_meanings_text" not in form:
        return existing
    return merge_word_metadata(parse_bullets(form["word_meanings_text"]), existing)
