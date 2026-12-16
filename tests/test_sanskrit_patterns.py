import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from export_static import clean_url, export
from models import Shloka
from sanskrit_workbench import (
    load_sanskrit_patterns, pattern_rules, sandhi_notes, validate_words,
)
import test_phase1_workbench as fixtures
from workbench_index import build_workbench_indexes


class PatternSchemaTests(unittest.TestCase):
    def test_all_26_patterns_have_bilingual_examples_and_sources(self):
        patterns = load_sanskrit_patterns()
        expected = set("""yan_sandhi savarna_dirgha guna_sandhi visarga_satva
            visarga_utva jashtva ngamudagama namah_caturthi panchami_hetau
            saptami_adhikarane shashthi_sambandha sambodhana anya_panchami
            tva_ta_abstract shatru_participle nyat_krtya kta_participle
            ktva_lyap lot_imperative lat_present shashthi_tatpurusha
            karmadharaya bahuvrihi dvandva nan_tatpurusha""".split())
        expected.add("visarga_repha")
        self.assertEqual(len(patterns), 26)
        self.assertEqual({p["id"] for p in patterns}, expected)
        for pattern in patterns:
            self.assertRegex(pattern["name_sa"], r"[\u0900-\u097f]")
            self.assertRegex(pattern["name_kn"], r"[\u0c80-\u0cff]")
            self.assertRegex(pattern["explanation_kn"], r"[\u0c80-\u0cff]")
            self.assertTrue(pattern["sources"])

    def test_causal_case_rule_is_not_mislabeled(self):
        rule = pattern_rules(["panchami_hetau"])[0]
        self.assertIn("2.3.23", rule["sutra"])
        self.assertIn("2.3.25", rule["sutra"])
        self.assertIn("instrumental", rule["explanation_en"])

    def test_loader_rejects_bad_schema_and_duplicate_ids(self):
        patterns = load_sanskrit_patterns()
        invalid = [
            {}, [None], [patterns[0], patterns[0]],
            [{**patterns[0], "examples": []}],
            [{**patterns[0], "category": "unknown"}],
            [{**patterns[0], "sources": [{"url": "javascript:x", "title": "bad"}]}],
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "patterns.json"
            for value in invalid:
                path.write_text(json.dumps(value), encoding="utf-8")
                with patch("sanskrit_workbench.PATTERNS_PATH", path):
                    load_sanskrit_patterns.cache_clear()
                    with self.assertRaises(ValueError):
                        load_sanskrit_patterns()
            load_sanskrit_patterns.cache_clear()

    def test_link_validation_rejects_unknown_duplicate_and_nonlist(self):
        word = {"word": "x", "script_word": "", "meaning": "test"}
        for ids in (None, "yan_sandhi", [None], ["missing"], ["yan_sandhi"] * 2):
            for key in ("pattern_ids", "sandhi_pattern_ids"):
                with self.assertRaises(ValueError):
                    validate_words([{**word, key: ids}])
        self.assertEqual(validate_words([word]), [word])
        validate_words([{**word, "pattern_ids": [], "sandhi_pattern_ids": ["yan_sandhi"]}])

    def test_structured_sandhi_notes_preserve_legacy_strings(self):
        note = {"text": "मयि + अविदुषि", "pattern_ids": ["yan_sandhi"]}
        word = {"word": "mayi", "script_word": "मयि", "meaning": "in me",
                "sandhi": "legacy note", "sandhi_pattern_ids": [], "sandhi_notes": [note]}
        validate_words([word])
        self.assertEqual(sandhi_notes([word])[0]["text"], "legacy note")
        self.assertEqual(sandhi_notes([word])[1], note)
        for invalid in ({}, [{"text": ""}], [{"text": "x", "pattern_ids": ["unknown"]}],
                        [{"text": "x", "source": "javascript:alert(1)"}]):
            with self.assertRaises(ValueError):
                validate_words([{**word, "sandhi_notes": invalid}])


class PatternRenderingTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkbenchTests.setUp(self)
        self.word = {
            "word": "mayi", "script_word": "ಮಯಿ", "meaning": "in me",
            "grammar": "Locative singular", "pattern_ids": ["saptami_adhikarane"],
            "sandhi_notes": [{"text": "मयि + अविदुषि → मय्यविदुषि",
                              "pattern_ids": ["yan_sandhi"]}],
        }
        with self.session() as db:
            db.get(Shloka, 1).word_meanings = [self.word]
            db.commit()

    def test_shloka_and_reader_have_linked_badges_and_bilingual_templates(self):
        for route in ("/shlokas/1", "/reader?grantha_id=1&level=all"):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200)
            html = response.get_data(as_text=True)
            for text in ('data-grammar-pattern="yan_sandhi"',
                         'data-grammar-pattern="saptami_adhikarane"',
                         'data-grammar-content="yan_sandhi"', "6.1.77", "ಯಣ್ ಸಂಧಿ"):
                self.assertIn(text, html)
            self.assertEqual(html.count('data-grammar-content="yan_sandhi"'), 1)
            self.assertIn("study-mode.js", html)

    def test_badges_escape_note_text_and_editor_rejects_invalid_ids(self):
        with self.session() as db:
            word = {**self.word, "sandhi_notes": [{"text": "<script>alert(1)</script>"}]}
            db.get(Shloka, 1).word_meanings = [word]
            db.commit()
        html = self.client.get("/shlokas/1").get_data(as_text=True)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        response = self.client.post("/shlokas/1/edit", data={
            "shloka_number": "1", "word_meanings_json":
                json.dumps([{**self.word, "pattern_ids": ["nonexistent"]}]),
        })
        self.assertEqual(response.status_code, 400)

    def test_reference_has_all_categories_and_client_filter_controls(self):
        response = self.client.get("/grammar?q=6.1.77&category=sandhi")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for category in ("sandhi", "vibhakti", "pratyaya", "samasa"):
            self.assertIn(f'value="{category}"', html)
        for text in ('id="grammar-query"', 'id="grammar-count"', 'id="grammar-empty"',
                     "grammar-reference.js"):
            self.assertIn(text, html)
        self.assertEqual(html.count('class="col-lg-6 grammar-reference"'), 26)

    def test_metadata_only_backfill_preserves_other_record_fields(self):
        from scripts.insert_record import upsert
        with self.session() as db:
            before = db.get(Shloka, 1)
            source = (before.original_text, before.padaccheda, before.anvaya)
            result = upsert(db, {
                "type": "shloka", "number": "1", "parent": {"grantha": "Test"},
                "word_meanings": [self.word],
            }, insert_only=False)
            self.assertEqual((result.original_text, result.padaccheda, result.anvaya), source)
            self.assertEqual(result.word_meanings, [self.word])
            db.rollback()

    def test_static_export_includes_reference_data_badges_and_clean_urls(self):
        import app as web
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export(root, web)
            self.assertEqual(json.loads((root / "data/sanskrit_patterns.json").read_text()),
                             load_sanskrit_patterns())
            html = (root / "shlokas/1/index.html").read_text()
            self.assertIn('href="/grammar/"', html)
            self.assertIn('data-grammar-pattern="yan_sandhi"', html)
            self.assertNotIn('href="/shlokas/1/edit"', html)
            reader = json.loads((root / "data/reader_data.json").read_text())
            self.assertEqual(reader["granthas"][0]["shlokas"][0]["id"], 1)
            chunk = json.loads((root / "data/reader/1/shloka_1.json").read_text())
            self.assertEqual(chunk["word_meanings"][0], self.word)
            self.assertIn('data-grammar-pattern="yan_sandhi"', chunk["rendered"])
            self.assertTrue((root / "grammar/index.html").is_file())
            self.assertTrue((root / "static/grammar-reference.js").is_file())
        self.assertEqual(clean_url("/grammar?q=6.1.77"), "/grammar/?q=6.1.77")


class CrossCorpusIndexTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkbenchTests.setUp(self)
        with self.session() as db:
            shloka = db.get(Shloka, 1)
            shloka.transliteration = "mayi aviduṣi"
            shloka.padaccheda = "Devanagari:\nमयि अविदुषि\nKannada:\nಮಯಿ ಅವಿದುಷಿ\nIAST:\nmayi aviduṣi"
            shloka.anvaya = shloka.padaccheda
            shloka.word_meanings = [{
                "word": "mayi", "script_word": "ಮಯಿ", "meaning": "in me",
                "devanagari": "मयि", "kannada": "ಮಯಿ", "root": "अस्मद्",
                "grammar": "सप्तमी एकवचनम् · Locative singular",
                "pattern_ids": ["saptami_adhikarane"],
                "sandhi": "मयि + अविदुषि → मय्यविदुषि",
                "sandhi_pattern_ids": ["yan_sandhi"],
            }]
            teeka = db.get(fixtures.Teeka, 1)
            teeka.word_meanings = [{
                "word": "guru", "script_word": "ಗುರು", "meaning": "teacher",
                "root": "गुरु", "grammar": "षष्ठी एकवचनम्",
                "pattern_ids": ["shashthi_sambandha"],
                "sandhi_notes": [{"text": "गुरोः + अपि → गुरोरपि",
                                  "pattern_ids": ["visarga_repha"]}],
            }]
            tippani = db.get(fixtures.Tippani, 1)
            tippani.word_meanings = [{
                "word": "namaḥ", "script_word": "ನಮಃ", "meaning": "obeisance",
                "root": "नमस्", "grammar": "अव्ययम्",
            }]
            db.commit()

    def test_roots_and_patterns_cover_all_record_levels_with_direct_links(self):
        from app import load_workbench_indexes
        with self.session() as db:
            indexes = load_workbench_indexes(db)
        roots = {item["key"]: item for item in indexes["roots"]}
        self.assertIn("अस्मद्", roots)
        self.assertIn("गुरु", roots)
        self.assertIn("नमस्", roots)
        self.assertEqual(
            {item["kind"] for item in roots["गुरु"]["occurrences"]}, {"teeka"}
        )
        self.assertEqual(roots["गुरु"]["occurrences"][0]["url"], "/shlokas/1")
        patterns = {item["id"]: item for item in indexes["patterns"]}
        self.assertEqual(patterns["yan_sandhi"]["occurrence_count"], 1)
        self.assertEqual(patterns["visarga_repha"]["occurrences"][0]["kind"], "teeka")
        self.assertEqual(patterns["shashthi_sambandha"]["occurrences"][0]["kind"], "teeka")
        self.assertGreater(len(indexes["practice_deck"]["cards"]), 0)
        self.assertTrue(any(card["mode"] == "sandhi" and
                            card["front"]["surface"]["devanagari"] == "मय्यविदुषि"
                            for card in indexes["practice_deck"]["cards"]))

    def test_empty_corpus_returns_empty_roots_and_deck_zero_pattern_counts(self):
        index = build_workbench_indexes([], load_sanskrit_patterns())
        self.assertEqual(index["roots"], [])
        self.assertEqual(index["practice_deck"]["cards"], [])
        self.assertEqual(len(index["patterns"]), 26)
        self.assertTrue(all(pattern["occurrence_count"] == 0 for pattern in index["patterns"]))

    def test_roots_practice_and_occurrence_links_render(self):
        for route in ("/roots", "/practice", "/grammar"):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)
        root_html = self.client.get("/roots?q=अस्मद्&grantha_id=1").get_data(as_text=True)
        self.assertIn('href="/shlokas/1"', root_html)
        self.assertIn("roots-index.js", root_html)
        grammar_html = self.client.get("/grammar").get_data(as_text=True)
        self.assertIn("Seen in", grammar_html)
        self.assertIn('href="/shlokas/1"', grammar_html)
        practice_html = self.client.get("/practice").get_data(as_text=True)
        self.assertIn("practice.js", practice_html)
        deck_response = self.client.get("/data/practice_deck.json")
        self.assertEqual(deck_response.status_code, 200)
        self.assertIn("cards", deck_response.get_json())

    def test_static_export_includes_dynamic_indexes_and_practice_deck(self):
        import app as web
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export(root, web)
            dhatu = json.loads((root / "data/dhatu_index.json").read_text())
            deck = json.loads((root / "data/practice_deck.json").read_text())
            self.assertIn("roots", dhatu)
            self.assertIn("patterns", dhatu)
            self.assertTrue(deck["cards"])
            self.assertTrue((root / "roots/index.html").is_file())
            self.assertTrue((root / "practice/index.html").is_file())
            self.assertTrue((root / "static/practice.js").is_file())
            self.assertTrue((root / "data/dhatu_index.json").is_file())
            self.assertTrue((root / "data/practice_deck.json").is_file())
            practice_html = (root / "practice/index.html").read_text()
            self.assertIn('src="/static/practice.js"', practice_html)
            self.assertNotIn('id="practice-deck"', practice_html)
            self.assertEqual(clean_url("/roots?q=asmat"), "/roots/?q=asmat")
            self.assertEqual(clean_url("/practice"), "/practice/")
