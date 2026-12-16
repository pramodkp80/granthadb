import json
import tempfile
import unittest
from pathlib import Path

import test_phase1_workbench as fixtures
from export_static import export
from ingest import get_or_create_grantha, upsert_teeka
from models import Grantha, Shloka, Teeka, Tippani
from scripts.insert_record import validate, upsert


class Phase4MetadataTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkbenchTests.setUp(self)

    def test_metadata_crud_and_invalid_values(self):
        created = self.client.post("/granthas/new", data={
            "grantha_name": "Register Test", "register": "upanishad",
        })
        self.assertEqual(created.status_code, 302)
        with self.session() as db:
            grantha = db.query(Grantha).filter_by(grantha_name="Register Test").one()
            self.assertEqual(grantha.register, "upanishad")
            grantha_id = grantha.id
        edited = self.client.post(f"/granthas/{grantha_id}/edit", data={
            "grantha_name": "Register Test", "register": "veda",
        })
        self.assertEqual(edited.status_code, 302)
        self.assertEqual(self.client.post("/granthas/new", data={
            "grantha_name": "Invalid Register", "register": "unknown",
        }).status_code, 400)

        self.assertEqual(self.client.post("/shlokas/1/teekas/new", data={
            "teeka_number": "2", "discourse_role": "purvapaksha",
        }).status_code, 302)
        with self.session() as db:
            teeka = db.query(Teeka).filter_by(teeka_number="2").one()
            self.assertEqual(teeka.discourse_role, "purvapaksha")
            teeka_id = teeka.id
        self.assertEqual(self.client.post(f"/teekas/{teeka_id}/edit", data={
            "teeka_number": "2", "discourse_role": "siddhanta",
        }).status_code, 302)
        self.assertEqual(self.client.post(f"/teekas/{teeka_id}/tippani/new", data={
            "tippani_number": "1", "discourse_role": "pramana",
        }).status_code, 302)
        with self.session() as db:
            tippani = db.query(Tippani).filter_by(teeka_id=teeka_id).one()
            self.assertEqual(tippani.discourse_role, "pramana")

        html = self.client.get("/shlokas/1").get_data(as_text=True)
        self.assertIn("Siddhānta / Conclusion", html)
        self.assertIn("Śruti / Pramāṇa Citation", html)

    def test_register_and_role_forms_and_reader_filters_render(self):
        grantha_html = self.client.get("/granthas/new").get_data(as_text=True)
        self.assertIn('name="register"', grantha_html)
        teeka_html = self.client.get("/shlokas/1/teekas/new").get_data(as_text=True)
        tippani_html = self.client.get("/teekas/1/tippani/new").get_data(as_text=True)
        self.assertIn('name="discourse_role"', teeka_html)
        self.assertIn('name="discourse_role"', tippani_html)
        reader_html = self.client.get(
            "/reader?grantha_id=1&level=all&sections=original_text"
        ).get_data(as_text=True)
        self.assertIn('id="reader_register"', reader_html)
        self.assertIn('id="reader_discourse_role"', reader_html)
        self.assertIn("phase4-metadata.js", reader_html)

    def test_vedic_unicode_and_comparison_render_without_text_loss(self):
        accents = "अ॒ग्निमी॑ळे॒ पुरोहि॑तम्"
        with self.session() as db:
            grantha = db.get(Grantha, 1)
            grantha.register = "veda"
            shloka = db.get(Shloka, 1)
            shloka.original_text = accents
            shloka.padaccheda = "अग्निम् । ईळे । पुरोहितम्"
            db.commit()
        html = self.client.get("/shlokas/1").get_data(as_text=True)
        self.assertIn(accents, html)
        self.assertIn("Padapāṭha (पदपाठः)", html)
        self.assertIn("Compare Saṁhitāpāṭha ↔ Padapāṭha", html)
        self.assertIn("vedic-accent", html)
        reader = self.client.get(
            "/reader?grantha_id=1&level=shloka&sections=padaccheda"
        ).get_data(as_text=True)
        self.assertIn(accents, reader)
        self.assertIn("Noto+Serif+Devanagari", self.client.get("/shlokas/1").get_data(as_text=True))

    def test_static_export_carries_register_roles_and_vedic_controls(self):
        with self.session() as db:
            grantha = db.get(Grantha, 1)
            grantha.register = "veda"
            shloka = db.get(Shloka, 1)
            shloka.original_text = "अ॒ग्निमी॑ळे॒"
            shloka.padaccheda = "अग्निम् । ईळे"
            teeka = db.get(Teeka, 1)
            teeka.discourse_role = "vyakhya"
            db.commit()
        import app as web

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export(root, web)
            html = (root / "shlokas/1/index.html").read_text(encoding="utf-8")
            self.assertIn("Padapāṭha (पदपाठः)", html)
            self.assertIn("Compare Saṁhitāpāṭha ↔ Padapāṭha", html)
            self.assertIn("Vyākhyā / Gloss", html)
            self.assertTrue((root / "static/phase4-metadata.js").is_file())
            reader = json.loads((root / "data/reader_data.json").read_text(encoding="utf-8"))
            grantha = reader["granthas"][0]
            self.assertEqual(grantha["register"], "veda")
            self.assertEqual(grantha["shlokas"][0]["url"], "/data/reader/1/shloka_1.json")
            chunk = json.loads((root / "data/reader/1/shloka_1.json").read_text(encoding="utf-8"))
            self.assertEqual(chunk["teekas"][0]["discourse_role"], "vyakhya")
            self.assertIn("Vyākhyā / Gloss", chunk["rendered"])
            reader_html = json.loads(
                (root / "data/reader/1.json").read_text(encoding="utf-8")
            )["rendered"]
            self.assertIn('id="reader_register"', reader_html)
            self.assertIn("phase4-metadata.js", reader_html)

    def test_json_ingestion_accepts_metadata_and_rejects_bad_values(self):
        self.assertFalse(validate({
            "type": "shloka", "number": "1", "parent": {"grantha": "Test"},
            "original_text": "verse", "word_meanings": [], "register": "stotra",
        }))
        self.assertFalse(validate({
            "type": "teeka", "number": "2", "parent": {"shloka_id": 1},
            "original_text": "text", "discourse_role": "mangala",
        }))
        self.assertTrue(validate({
            "type": "teeka", "number": "2", "parent": {"shloka_id": 1},
            "original_text": "text", "discourse_role": "bad",
        }))
        with self.session() as db:
            grantha = db.query(Grantha).one()
            grantha.register = "stotra"
            shloka = upsert(db, {
                "type": "teeka", "number": "2", "parent": {"shloka_id": 1},
                "original_text": "commentary", "discourse_role": "vyakhya",
            }, insert_only=False)
            self.assertEqual(shloka.discourse_role, "vyakhya")
            db.rollback()

    def test_text_ingestion_accepts_optional_register_and_role(self):
        parsed = {
            "shloka_number": "2", "original_text": "टीका",
            "transliteration": "", "english_translation": "",
            "word_meanings": [], "overall_summary": "",
        }
        with self.session() as db:
            grantha = get_or_create_grantha(db, "Test", register="stotra")
            teeka = upsert_teeka(db, 1, parsed, "2", "", "vyakhya")
            self.assertEqual(grantha.register, "stotra")
            self.assertEqual(teeka.discourse_role, "vyakhya")


if __name__ == "__main__":
    unittest.main()
