"""Build read-only cross-corpus indexes and client-side Sanskrit practice cards."""

import re
import unicodedata

from sanskrit_workbench import (
    annotation_scripts, load_sanskrit_patterns, sandhi_notes, script_variants, word_scripts,
)


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split()).casefold()


def _record_data(record, kind: str):
    if kind == "shloka":
        shloka = record
        number = record.shloka_number
    elif kind == "teeka":
        shloka = record.shloka
        number = record.teeka_number
    else:
        shloka = record.teeka.shloka
        number = record.tippani_number
    return {
        "kind": kind,
        "number": str(number),
        "record_id": record.id,
        "shloka_id": shloka.id,
        "url": f"/shlokas/{shloka.id}",
        "grantha_id": shloka.grantha_id,
        "grantha_name": shloka.grantha.grantha_name,
        "original_text": record.original_text or "",
        "transliteration": record.transliteration or "",
        "padaccheda": record.padaccheda or "",
        "anvaya": record.anvaya or "",
        "words": record.word_meanings or [],
        "context_transliteration": shloka.transliteration or "",
        "context_original_text": shloka.original_text or "",
    }


def _record_label(record):
    prefix = {"shloka": "Shloka", "teeka": "Teeka", "tippani": "Tippani"}[record["kind"]]
    return f"{record['grantha_name']} {prefix} #{record['number']}"


def _pattern_ids(word):
    ids = set(word.get("pattern_ids", []))
    ids.update(word.get("sandhi_pattern_ids", []))
    ids.update(
        pattern_id
        for note in word.get("sandhi_notes", [])
        for pattern_id in note.get("pattern_ids", [])
    )
    return ids


def _sandhi_surface(text: str) -> str:
    """Extract only the joined form, never leaking the split onto a card front."""
    if "→" in text:
        return text.split("→", 1)[1].split("·", 1)[0].strip().rstrip(".")
    if "=" in text:
        return text.split("=", 1)[0].strip().rstrip(".")
    return ""


def _add_practice_cards(deck, record, contexts):
    context_variants = script_variants(record["context_transliteration"])
    context = context_variants or script_variants(record["context_original_text"])
    context_id = f"shloka:{record['shloka_id']}"
    if context:
        contexts[context_id] = context
    for index, word in enumerate(record["words"]):
        if not any(word.get(key) for key in
                   ("root", "grammar", "samasa", "meaning", "meaning_en", "meaning_kn")):
            continue
        variants = word_scripts(word)
        root = word.get("root", "")
        grammar = word.get("grammar", "")
        samasa = word.get("samasa", "")
        vigraha = word.get("vigraha", "")
        if not (root or grammar or samasa or word.get("meaning")):
            continue
        deck.append({
            "id": f"{record['kind']}:{record['record_id']}:pada:{index}",
            "mode": "pada",
            "grantha_id": record["grantha_id"],
            "grantha_name": record["grantha_name"],
            "kind": record["kind"],
            "record_label": _record_label(record),
            "url": record["url"],
            "front": {"word": variants, "context_id": context_id},
            "back": {
                "root": annotation_scripts(root),
                "grammar": annotation_scripts(grammar),
                "samasa": annotation_scripts(samasa),
                "vigraha": annotation_scripts(vigraha),
                "meaning_en": word.get("meaning_en", ""),
                "meaning_kn": word.get("meaning_kn", ""),
                "meaning": word.get("meaning", ""),
            },
        })

    note_index = 0
    for word in record["words"]:
        for note in sandhi_notes([word]):
            pattern_ids = note.get("pattern_ids", [])
            surface = _sandhi_surface(note.get("text", ""))
            if not surface or not pattern_ids:
                continue
            rules = [p for p in load_sanskrit_patterns() if p["id"] in pattern_ids]
            deck.append({
                "id": f"{record['kind']}:{record['record_id']}:sandhi:{note_index}",
                "mode": "sandhi",
                "grantha_id": record["grantha_id"],
                "grantha_name": record["grantha_name"],
                "kind": record["kind"],
                "record_label": _record_label(record),
                "url": record["url"],
                "front": {"surface": script_variants(surface)},
                "back": {
                    "split": annotation_scripts(note.get("text", "")),
                    "rules": [{"name": p["name_en"], "name_sa": p["name_sa"],
                               "name_kn": p["name_kn"], "sutra": p["sutra"]} for p in rules],
                },
            })
            note_index += 1

    if record["padaccheda"] or record["anvaya"]:
        source = record["transliteration"] or record["original_text"]
        deck.append({
            "id": f"{record['kind']}:{record['record_id']}:anvaya",
            "mode": "anvaya",
            "grantha_id": record["grantha_id"],
            "grantha_name": record["grantha_name"],
            "kind": record["kind"],
            "record_label": _record_label(record),
            "url": record["url"],
            "front": {"verse": script_variants(source)},
            "back": {
                "padaccheda": script_variants(record["padaccheda"]),
                "anvaya": script_variants(record["anvaya"]),
            },
        })


def build_workbench_indexes(granthas, patterns=None):
    """Return normalized root occurrences, pattern occurrences, and practice deck."""
    patterns = patterns if patterns is not None else load_sanskrit_patterns()
    pattern_map = {
        pattern["id"]: {**pattern, "occurrences": [], "occurrence_count": 0}
        for pattern in patterns
    }
    roots_by_key = {}
    deck = []
    contexts = {}

    def visit(record, kind):
        data = _record_data(record, kind)
        label = _record_label(data)
        seen_patterns = set()
        for word_index, word in enumerate(data["words"]):
            root = word.get("root", "")
            if root.strip():
                normalized = _normalized(root)
                root_group = roots_by_key.setdefault(normalized, {
                    "key": normalized,
                    "root": root.strip(),
                    "scripts": annotation_scripts(root.strip()),
                    "occurrences": [],
                })
                root_group["occurrences"].append({
                    "grantha_id": data["grantha_id"],
                    "grantha_name": data["grantha_name"],
                    "kind": kind,
                    "record_label": label,
                    "number": data["number"],
                    "word": word.get("word", ""),
                    "script_word": word.get("devanagari") or word.get("script_word", ""),
                    "scripts": word_scripts(word),
                    "grammar": word.get("grammar", ""),
                    "shloka_id": data["shloka_id"],
                    "url": data["url"],
                })
            for pattern_id in _pattern_ids(word):
                if pattern_id in pattern_map:
                    seen_patterns.add(pattern_id)
        for note in (note for word in data["words"] for note in sandhi_notes([word])):
            for pattern_id in note.get("pattern_ids", []):
                if pattern_id in pattern_map:
                    seen_patterns.add(pattern_id)
        for pattern_id in seen_patterns:
            pattern_map[pattern_id]["occurrences"].append({
                "grantha_id": data["grantha_id"],
                "grantha_name": data["grantha_name"],
                "kind": kind,
                "record_label": label,
                "number": data["number"],
                "shloka_id": data["shloka_id"],
                "url": data["url"],
            })
        _add_practice_cards(deck, data, contexts)

    for grantha in granthas:
        for shloka in grantha.shlokas:
            visit(shloka, "shloka")
            for teeka in shloka.teekas:
                visit(teeka, "teeka")
                for tippani in teeka.tippani_list:
                    visit(tippani, "tippani")

    roots = []
    for index, value in enumerate(roots_by_key.values()):
        value["slug"] = f"{index + 1}"
        value["occurrences"].sort(key=lambda o: (
            o["grantha_name"].casefold(), o["kind"], o["number"], o["word"].casefold()
        ))
        value["occurrence_count"] = len(value["occurrences"])
        roots.append(value)
    roots.sort(key=lambda root: root["root"].casefold())
    for pattern in pattern_map.values():
        pattern["occurrences"].sort(key=lambda o: (
            o["grantha_name"].casefold(), o["kind"], o["number"]
        ))
        pattern["occurrence_count"] = len(pattern["occurrences"])
    deck.sort(key=lambda card: (
        card["grantha_name"].casefold(), card["kind"], card["record_label"], card["id"]
    ))
    return {
        "roots": roots,
        "patterns": list(pattern_map.values()),
        "practice_deck": {
            "grantha_options": [
                {"id": grantha.id, "name": grantha.grantha_name} for grantha in granthas
            ],
            "contexts": contexts,
            "cards": deck,
        },
    }
