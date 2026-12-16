import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base, Grantha, Shloka, Teeka, Tippani
from parser import parse_shloka_block
from ingest import _fill_content
from export_static import fields, static_html
from scripts.insert_record import validate

with patch("models.init_db"):
    from app import app, related_dvaita_terms


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)
        with self.session() as db:
            s = Shloka(
                shloka_number="1", original_text="ನಮಸ್ತುಭ್ಯಂ",
                padaccheda="namaḥ\ntubhyam", anvaya="deva, tubhyaṃ namaḥ",
                english_translation="Salutations", overall_summary="A prayer",
            )
            t = Teeka(teeka_number="1", original_text="टीका", padaccheda="namaḥ")
            tp = Tippani(tippani_number="1", original_text="टिप्पणी", anvaya="namaḥ")
            t.tippani_list = [tp]
            s.teekas = [t]
            db.add(Grantha(grantha_name="Test", shlokas=[s]))
            db.commit()
        self.addCleanup(self.engine.dispose)
        self.db_patch = patch("app.get_db", side_effect=self.session)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.terms = [{
            "id": "namah", "term": "Salutations", "aliases": ["namaḥ"],
            "definition": {"en": "Salutations", "kn": ""},
            "sources": [], "script": "", "kannada": "",
        }]
        self.term_patch = patch("app.load_dvaita_terms", return_value=self.terms)
        self.term_patch.start()
        self.addCleanup(self.term_patch.stop)
        self.client = app.test_client()

    def test_optional_columns_and_export_fields(self):
        for model in (Shloka, Teeka, Tippani):
            for field in ("padaccheda", "anvaya"):
                self.assertTrue(model.__table__.c[field].nullable)
                self.assertEqual(model.__table__.c[field].default.arg, "")
        with self.session() as db:
            self.assertEqual(fields(db.get(Shloka, 1))["padaccheda"], "namaḥ\ntubhyam")
            self.assertEqual(fields(db.get(Teeka, 1))["anvaya"], "")

    def test_all_edit_forms_load_optional_fields(self):
        for route in ("/shlokas/1/edit", "/teekas/1/edit", "/tippani/1/edit"):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)
            html = response.get_data(as_text=True)
            self.assertIn('name="padaccheda"', html)
            self.assertIn('name="anvaya"', html)

    def test_all_new_forms_have_optional_fields(self):
        for route in (
            "/granthas/1/shlokas/new", "/shlokas/1/teekas/new", "/teekas/1/tippani/new"
        ):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)
            self.assertIn('name="padaccheda"', response.get_data(as_text=True))

    def test_create_and_edit_all_levels_and_preserve_on_legacy_post(self):
        cases = (
            (Shloka, "/granthas/1/shlokas/new", "/shlokas/{id}/edit", "shloka_number"),
            (Teeka, "/shlokas/1/teekas/new", "/teekas/{id}/edit", "teeka_number"),
            (Tippani, "/teekas/1/tippani/new", "/tippani/{id}/edit", "tippani_number"),
        )
        for model, create, edit, number in cases:
            payload = {number: "2", "original_text": "text", "padaccheda": "split", "anvaya": "order"}
            self.assertEqual(self.client.post(create, data=payload).status_code, 302)
            with self.session() as db:
                record = db.query(model).filter(getattr(model, number) == "2").one()
                record_id = record.id
                self.assertEqual((record.padaccheda, record.anvaya), ("split", "order"))
            payload.update(padaccheda="new split", anvaya="new order")
            self.assertEqual(self.client.post(edit.format(id=record_id), data=payload).status_code, 302)
            payload.pop("padaccheda")
            payload.pop("anvaya")
            self.assertEqual(self.client.post(edit.format(id=record_id), data=payload).status_code, 302)
            with self.session() as db:
                record = db.get(model, record_id)
                self.assertEqual((record.padaccheda, record.anvaya), ("new split", "new order"))
            payload.update(padaccheda="", anvaya="")
            self.client.post(edit.format(id=record_id), data=payload)
            with self.session() as db:
                record = db.get(model, record_id)
                self.assertEqual((record.padaccheda, record.anvaya), ("", ""))

    def test_reader_sections_keys_raw_fallback_and_glossary(self):
        response = self.client.get("/reader?grantha_id=1&level=all&sections=padaccheda&sections=anvaya")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for key in ("shloka:1", "teeka:1", "tippani:1"):
            self.assertIn(f'data-study-card="{key}"', html)
        self.assertIn('value="padaccheda"', html)
        self.assertIn('value="anvaya"', html)
        self.assertIn('data-glossary-term="namah"', html)
        self.assertIn("ನಮಸ್ತುಭ್ಯಂ", html)
        self.assertIn("hidden data-study-raw", html)

    def test_shloka_layers_popover_templates_and_static_readonly_controls(self):
        html = self.client.get("/shlokas/1").get_data(as_text=True)
        self.assertIn('data-study-toggle', html)
        self.assertIn('data-glossary-term="namah"', html)
        self.assertEqual(html.count('data-glossary-content="namah"'), 1)
        exported = static_html(html)
        self.assertIn("study-mode.js", exported)
        self.assertIn("glossary-popovers.js", exported)
        self.assertNotIn('action="/shlokas/1/delete"', exported)
        self.assertNotIn('href="/shlokas/1/edit"', exported)

    def test_new_fields_are_glossary_searchable(self):
        for field in ("padaccheda", "anvaya"):
            self.assertEqual(
                related_dvaita_terms(SimpleNamespace(**{field: "namaḥ ।"}), self.terms),
                self.terms,
            )
            self.assertEqual(
                related_dvaita_terms(SimpleNamespace(**{field: "anamaḥ"}), self.terms), []
            )

    def test_parser_optional_blocks_and_legacy_ingestion_preserves_enrichment(self):
        legacy = "Shloka Transliteration\nnamaḥ || 1 ||\nEnglish Translation\nSalutations"
        parsed = parse_shloka_block(legacy)
        self.assertNotIn("padaccheda", parsed)
        self.assertNotIn("anvaya", parsed)
        record = SimpleNamespace(padaccheda="keep split", anvaya="keep order")
        _fill_content(record, parsed)
        self.assertEqual((record.padaccheda, record.anvaya), ("keep split", "keep order"))
        parsed = parse_shloka_block(
            legacy + "\nPadaccheda (Sandhi Split)\nnamaḥ\ntubhyam\nAnvaya (Prose Order)\ntubhyaṃ namaḥ"
        )
        self.assertEqual(parsed["padaccheda"], "namaḥ\ntubhyam")
        self.assertEqual(parsed["anvaya"], "tubhyaṃ namaḥ")
        _fill_content(record, parsed)
        self.assertEqual(record.padaccheda, parsed["padaccheda"])
        self.assertFalse(validate({"type": "shloka", "number": "1", "padaccheda": "namaḥ"}))


if __name__ == "__main__":
    unittest.main()
