import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base, Grantha, Shloka, Teeka, Tippani

with patch("models.init_db"):
    from app import app


class ReaderAuthorFilterTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)
        with self.session() as db:
            grantha = Grantha(grantha_name="Test Grantha")
            shloka = Shloka(shloka_number="1", original_text="Shloka content")
            teeka = Teeka(teeka_number="1", original_text="Teeka content")
            teeka.tippani_list = [
                Tippani(tippani_number="1", tippani_author="Alice", original_text="Alice content"),
                Tippani(tippani_number="2", tippani_author="Bob", original_text="Bob content"),
            ]
            shloka.teekas = [teeka]
            grantha.shlokas = [shloka]
            other = Grantha(grantha_name="Other Grantha")
            other_teeka = Teeka(teeka_number="1", original_text="Other teeka")
            other_teeka.tippani_list = [
                Tippani(tippani_number="1", tippani_author="Carol", original_text="Carol content"),
            ]
            other_shloka = Shloka(shloka_number="1", original_text="Other shloka")
            other_shloka.teekas = [other_teeka]
            other.shlokas = [other_shloka]
            db.add_all([grantha, other])
            db.commit()
        self.db_patch = patch("app.get_db", side_effect=self.session)
        self.glossary_patch = patch("app.load_dvaita_terms", return_value=[])
        self.db_patch.start()
        self.glossary_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.glossary_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.client = app.test_client()

    def read(self, **params):
        return self.client.get("/reader", query_string={
            "grantha_id": "1", "sections": "original_text", **params
        }).get_data(as_text=True)

    def test_selected_author_preserves_other_levels(self):
        page = self.read(level="all", tippani_author="Alice")
        for text in ("Shloka content", "Teeka content", "Alice content"):
            self.assertIn(text, page)
        self.assertNotIn("Bob content", page)
        self.assertIn('data-kind="tippani" data-author="Alice"', page)
        self.assertIn('value="Alice" selected', page)

    def test_all_authors_and_tippani_only(self):
        page = self.read(level="tippani")
        self.assertIn("Alice content", page)
        self.assertIn("Bob content", page)
        self.assertNotIn("Shloka content", page)
        self.assertNotIn("Teeka content", page)
        page = self.read(level="tippani", tippani_author="Bob")
        self.assertNotIn("Alice content", page)
        self.assertIn("Bob content", page)

    def test_author_does_not_hide_shlokas_when_level_excludes_tippanis(self):
        page = self.read(level="shloka_teeka", tippani_author="Bob")
        self.assertIn("Shloka content", page)
        self.assertIn("Teeka content", page)
        self.assertNotIn("Bob content", page)

    def test_authors_are_scoped_to_selected_grantha(self):
        page = self.read(level="tippani")
        self.assertIn('<option value="Alice"', page)
        self.assertNotIn('<option value="Carol"', page)
        self.assertIn('"1": ["Alice", "Bob"]', page)
        self.assertIn('"2": ["Carol"]', page)
        page = self.read(level="tippani", tippani_author="Carol")
        self.assertIn("Alice content", page)
        self.assertIn("Bob content", page)

    def test_author_field_hidden_unless_level_includes_tippanis(self):
        page = self.read(level="shloka_teeka")
        self.assertIn('id="tippani_author_field" hidden', page)
        page = self.read(level="all")
        self.assertNotIn('id="tippani_author_field" hidden', page)

    def test_show_without_sections_defaults_to_all_sections(self):
        page = self.client.get("/reader", query_string={
            "grantha_id": "1", "level": "shloka"
        }).get_data(as_text=True)
        self.assertIn("Shloka content", page)
        self.assertIn('value="overall_summary" id="sec_overall_summary"\n                     checked', page)


if __name__ == "__main__":
    unittest.main()
