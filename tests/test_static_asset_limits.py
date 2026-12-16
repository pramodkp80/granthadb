import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import export_static


class StaticAssetLimitTests(unittest.TestCase):
    def test_limit_rejects_threshold_and_preserves_existing_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage, dist = root / "stage", root / "dist"
            stage.mkdir()
            dist.mkdir()
            (dist / "existing.txt").write_text("unchanged")
            asset = stage / "large.json"
            with asset.open("wb") as file:
                file.truncate(20 * 1024 * 1024)
            with patch.object(export_static, "DIST", dist):
                with self.assertRaisesRegex(ValueError, "under-20 MiB"):
                    export_static.publish(stage)
            self.assertEqual((dist / "existing.txt").read_text(), "unchanged")
            self.assertFalse((dist / "large.json").exists())

    def test_unmanaged_large_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage, dist = root / "stage", root / "dist"
            stage.mkdir()
            dist.mkdir()
            with (dist / "unmanaged").open("wb") as file:
                file.truncate(20 * 1024 * 1024)
            with patch.object(export_static, "DIST", dist):
                with self.assertRaisesRegex(ValueError, "Unmanaged"):
                    export_static.publish(stage)

    def test_json_is_compact_unicode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export_static.write_json(root, "data/test.json", {"अ": ["ಕ", "ā"]})
            text = (root / "data/test.json").read_text(encoding="utf-8")
            self.assertEqual(text, '{"अ":["ಕ","ā"]}')
            self.assertEqual(json.loads(text), {"अ": ["ಕ", "ā"]})

    def test_reader_groups_preserve_markup_and_map_commentary_to_shloka(self):
        html = ('<div id="readerResults"><div class="reader-group mb-3">'
                '<div data-study-card="teeka:5"><br/><span>पाठः</span></div></div>'
                '<div class="glossary-popover-templates"><template>Term</template></div></div>')
        records = [{"id": 3, "teekas": [{"id": 5, "tippanis": []}]}]
        shell, groups = export_static.split_reader_groups(html, records)
        self.assertIn('<template>Term</template>', shell)
        self.assertNotIn("पाठः", shell)
        self.assertIn('<br/><span>पाठः</span>', groups[3])
