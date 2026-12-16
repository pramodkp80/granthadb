import unittest
from types import SimpleNamespace
from unittest.mock import patch

with patch("models.init_db"):
    from app import highlight_glossary_terms, related_dvaita_terms


class GlossaryBoundaryTests(unittest.TestCase):
    def test_related_and_highlight_use_the_same_indic_boundaries(self):
        cases = [
            ("ಭೇದ", "ಭೇದಿಸಲ್ಪಡುತ್ತವೆ", False),
            ("ಭಾವ", "ಅವಿನಾಭಾವಿ", False),
            ("ಕ", "ಕಿ", False),
            ("शक्त", "शक्ति", False),
            ("शक्ति", "शक्तिमान्", False),
            ("राम", "रामः", False),
            ("tattva", "tattvavāda", False),
            ("ಭೇದ", "(ಭೇದ)", True),
            ("ಭೇದಿಸಲ್ಪಡುತ್ತವೆ", "ಭೇದಿಸಲ್ಪಡುತ್ತವೆ", True),
            ("ಅವಿನಾಭಾವಿ", "ಅವಿನಾಭಾವಿ ।", True),
            ("शक्ति", "शक्ति ।", True),
            ("शक्ति", "शक्ति।", True),
            ("शक्ति", "शक्ति॥", True),
            ("शक्ति", "।शक्ति", True),
            ("शक्ति", "॥शक्ति", True),
            ("रामः", "रामः", True),
            ("tattva", "tattva, TATTVA", True),
        ]
        for alias, text, expected in cases:
            with self.subTest(alias=alias, text=text):
                term = {"id": "test", "term": alias, "aliases": [alias]}
                record = SimpleNamespace(original_text=text, word_meanings=[])
                self.assertEqual(bool(related_dvaita_terms(record, [term])), expected)
                self.assertEqual(
                    'data-glossary-term="test"' in str(highlight_glossary_terms(text, [term])),
                    expected,
                )

    def test_highlighting_escapes_text_and_prefers_longest_alias(self):
        terms = [
            {"id": "short", "term": "bhāva", "aliases": ["bhāva"]},
            {"id": "long", "term": "a-bhāva", "aliases": ["a-bhāva"]},
        ]
        result = str(highlight_glossary_terms("<a-bhāva> & bhāva", terms))
        self.assertIn('&lt;<button type="button"', result)
        self.assertIn('data-glossary-term="long"', result)
        self.assertIn('data-glossary-term="short"', result)
        self.assertIn("&gt; &amp;", result)


if __name__ == "__main__":
    unittest.main()
