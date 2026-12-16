"""Script display and optional grammar metadata shared by Flask and export."""

import json
import re
from functools import lru_cache

from indic_transliteration import sanscript

GRAMMAR_LABEL = "Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)"
GRAMMAR_FIELDS = (
    "devanagari", "kannada", "root", "grammar", "sandhi", "samasa",
    "vigraha", "role", "meaning_kn", "meaning_en", "source",
)
ANALYSIS_FIELDS = ("root", "grammar", "sandhi", "samasa", "vigraha", "role")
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


def grammar_words(words: list) -> list:
    return [word for word in words if any(word.get(field) for field in ANALYSIS_FIELDS)]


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
