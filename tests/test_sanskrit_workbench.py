import unittest
from html import unescape

from werkzeug.datastructures import MultiDict

from sanskrit_workbench import (
    GRAMMAR_LABEL, edited_words, grammar_words, script_variants, validate_words, word_scripts,
)
import test_phase1_workbench as fixtures


class ScriptTests(unittest.TestCase):
    def test_iast_indic_and_kannada_roundtrip(self):
        expected = {"devanagari": "मयि", "kannada": "ಮಯಿ", "iast": "mayi"}
        for original in expected.values():
            self.assertEqual(script_variants(original), expected)
        self.assertEqual(script_variants("aparādhyan")["devanagari"], "अपराध्यन्")
        self.assertEqual(script_variants("Mayi")["devanagari"], "मयि")

    def test_explicit_reviewed_script_variants(self):
        text = "Devanagari:\nनमः\nKannada:\nನಮಃ\nIAST:\nnamaḥ"
        self.assertEqual(script_variants(text), {
            "devanagari": "नमः", "kannada": "ನಮಃ", "iast": "namaḥ"
        })
        with self.assertRaises(ValueError):
            script_variants("Devanagari:\nनमः\nIAST:\nnamaḥ")
        with self.assertRaises(ValueError):
            script_variants(text + "\nIAST:\nnamaḥ")
        self.assertEqual(script_variants(""), {})

    def test_explicit_word_scripts_override_automatic_conversion(self):
        result = word_scripts({
            "word": "Mayi", "devanagari": "मयि", "kannada": "ಮಯಿ", "script_word": "mayī"
        })
        self.assertEqual(result, {"devanagari": "मयि", "kannada": "ಮಯಿ", "iast": "Mayi"})

    def test_optional_grammar_validation_and_no_inference(self):
        word = {"word": "mayi", "script_word": "ಮಯಿ", "meaning": "upon me"}
        self.assertEqual(grammar_words([word]), [])
        self.assertEqual(validate_words([word]), [word])
        for invalid in ({}, [None], [{**word, "grammar": []}], [{**word, "source": "javascript:alert(1)"}]):
            with self.assertRaises(ValueError):
                validate_words(invalid)


class GrammarIntegrationTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkbenchTests.setUp(self)
        self.word = {
            "word": "mayi", "script_word": "ಮಯಿ", "meaning": "upon me / ನನ್ನ ಮೇಲೆ",
            "devanagari": "मयि", "kannada": "ಮಯಿ", "root": "अस्मद् (ಅಸ್ಮದ್)",
            "grammar": "सप्तमी एकवचनम् · Locative Sg. · ಸಪ್ತಮೀ",
            "sandhi": "मय्यविदुषि = मयि + अविदुषि · यण् सन्धिः · 6.1.77",
            "role": "अधिकरणम् / ಅಧಿಕರಣ",
            "source": "https://ashtadhyayi.com/sutraani/6/1/77",
        }
        from models import Shloka
        with self.session() as db:
            db.get(Shloka, 1).word_meanings = [self.word]
            db.commit()

    def test_grammar_default_reader_and_independent_checkbox(self):
        for route in ("/shlokas/1", "/reader?grantha_id=1"):
            html = unescape(self.client.get(route).get_data(as_text=True))
            for text in (GRAMMAR_LABEL, "Sandhi Breakdowns", "Root / Dhātu", "सप्तमी", "ಮಯಿ", "Anvaya with Grammatical Roles"):
                self.assertIn(text, html)
            self.assertIn('data-sanskrit-script="devanagari"', html)
        html = self.client.get("/reader?grantha_id=1&sections=grammar").get_data(as_text=True)
        self.assertIn("सप्तमी", html)
        self.assertIn('value="grammar"', html)

    def test_legacy_edit_keeps_metadata_and_structured_edit_saves(self):
        import json
        from app import text_to_words
        from models import Shloka
        form = MultiDict({"word_meanings_text": "• mayi (ಮಯಿ): new meaning"})
        words = edited_words(form, [self.word], text_to_words)
        self.assertEqual(words[0]["grammar"], self.word["grammar"])
        self.assertEqual(words[0]["meaning"], "new meaning")
        changed = {**self.word, "grammar": "reviewed label"}
        response = self.client.post("/shlokas/1/edit", data={
            "shloka_number": "1", "word_meanings_json": json.dumps([changed]),
            "word_meanings_text": "• mayi (ಮಯಿ): upon me / ನನ್ನ ಮೇಲೆ",
        })
        self.assertEqual(response.status_code, 302)
        with self.session() as db:
            self.assertEqual(db.get(Shloka, 1).word_meanings, [changed])

    def test_invalid_json_and_conflicting_editor_changes_are_visible_errors(self):
        import json
        for payload in (
            {"word_meanings_json": "[invalid"},
            {"padaccheda": "Devanagari:\nनमः\nIAST:\nnamaḥ"},
            {"word_meanings_json": json.dumps([{**self.word, "grammar": "changed"}]),
             "word_meanings_text": "• mayi (ಮಯಿ): also changed"},
        ):
            response = self.client.post("/shlokas/1/edit", data={"shloka_number": "1", **payload})
            self.assertEqual(response.status_code, 400)

    def test_new_grammar_aliases_are_highlighted_and_static_fields_include_metadata(self):
        from app import related_dvaita_terms
        from export_static import fields
        from models import Shloka
        terms = [{"id": "mayi", "aliases": ["सप्तमी"]}]
        with self.session() as db:
            record = db.get(Shloka, 1)
            self.assertEqual(related_dvaita_terms(record, terms), terms)
            self.assertEqual(fields(record)["grammar"], [self.word])


if __name__ == "__main__":
    unittest.main()
