import io
import builtins
import json
import re
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import scripts.enrich_sanskrit as enrich
from models import Base, Grantha, Shloka, Teeka, Tippani
from sanskrit_workbench import load_sanskrit_patterns


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


class EnrichSanskritTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "fixture.sqlite"
        self.output = Path(self.directory.name) / "draft.json"
        self.engine = create_engine(f"sqlite:///{self.database}")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(self.engine)
        with self.session() as db:
            grantha = Grantha(grantha_name="Test Stotra", register="stotra")
            shloka = Shloka(
                shloka_number="1", original_text="अग्निम्",
                transliteration="agnim", padaccheda="",
                word_meanings=[{
                    "word": "agnim", "script_word": "ಅಗ್ನಿಮ್",
                    "meaning": "fire",
                }],
                teekas=[Teeka(
                    teeka_number="1", original_text="टीका", discourse_role="",
                    tippani_list=[Tippani(
                        tippani_number="1", original_text="टिप्पणी",
                    )],
                )],
            )
            grantha.shlokas = [shloka]
            db.add(grantha)
            db.commit()
        self.addCleanup(self.engine.dispose)
        self.patterns = load_sanskrit_patterns()

    def response_result(self, *, pattern_ids=None, meaning="fire"):
        return {
            "padaccheda": {
                "devanagari": "अग्निम्", "kannada": "ಅಗ್ನಿಮ್", "iast": "agnim",
            },
            "anvaya": {
                "devanagari": "अग्निम् [पश्यति]", "kannada": "ಅಗ್ನಿಮ್ [ಪಶ್ಯತಿ]",
                "iast": "agnim [paśyati]",
            },
            "word_meanings": [{
                "word": "agnim", "script_word": "ಅಗ್ನಿಮ್", "meaning": meaning,
                "devanagari": "अग्निम्", "kannada": "ಅಗ್ನಿಮ್",
                "root": "अग्नि", "grammar": "द्वितीया एकवचनम् · Accusative singular",
                "samasa": "", "vigraha": "",
                "pattern_ids": pattern_ids or [],
                "sandhi_notes": [],
            }],
            "review_notes": [],
        }

    def key_terms_result(self):
        word = self.response_result()["word_meanings"][0]
        return {
            "word_meanings": [{**word, "word": f"term{i}"} for i in range(5)],
            "kannada_anuvada": "ಕರಡು ಅನುವಾದ",
            "overall_summary": "Draft summary.",
            "discourse_role": "vyakhya",
            "review_notes": [],
        }

    def test_local_transliteration_and_missing_dependency(self):
        result, notes = enrich.local_transliterations({
            "original_text": "रामः ॥ १ ॥", "transliteration": "",
            "kannada_transliteration": "",
        })
        self.assertIn("rāmaḥ", result["transliteration"])
        self.assertIn("ರಾಮಃ", result["kannada_transliteration"])
        self.assertTrue(notes)
        result, _ = enrich.local_transliterations({
            "original_text": "ರಾಮಃ", "transliteration": "stored",
            "kannada_transliteration": "",
        })
        self.assertEqual(result, {"kannada_transliteration": "ರಾಮಃ"})
        result, notes = enrich.local_transliterations({"original_text": "राम ರಾಮ"})
        self.assertEqual(result, {})
        self.assertIn("mixed", notes[0])
        original_import = builtins.__import__
        def without_library(name, *args, **kwargs):
            if name == "indic_transliteration":
                raise ModuleNotFoundError("missing", name="indic_transliteration")
            return original_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=without_library):
            result, notes = enrich.local_transliterations({"original_text": "रामः"})
        self.assertEqual(result, {})
        self.assertIn("install", notes[0])

    def test_tippani_key_terms_draft_and_resume(self):
        with self.session() as db:
            row = db.query(Tippani).one()
            row.english_translation = "Already reviewed."
            db.commit()
        result = self.key_terms_result()
        result["english_translation"] = "Should never overwrite."
        envelope = {"candidates": [{"content": {"parts": [
            {"text": json.dumps({"records": [{"record_id": 1, "draft": result}]}, ensure_ascii=False)}
        ]}}]}
        args = ["--type", "tippani", "--all", "--database", str(self.database),
                "--out", str(self.output)]
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=FakeResponse(envelope)) as api, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(args), 0)
        prompt = json.loads(api.call_args.args[0].data)["contents"][0]["parts"][0]["text"]
        self.assertIn("5–12 key", prompt)
        self.assertIn("Do not return already-populated translations", prompt)
        saved = json.loads(self.output.read_text(encoding="utf-8"))[0]
        self.assertEqual(saved["enrichment_mode"], "key-terms")
        self.assertEqual(len(saved["word_meanings"]), 5)
        self.assertNotIn("english_translation", saved)
        self.assertNotIn("padaccheda", saved)
        self.assertNotIn("anvaya", saved)
        self.assertTrue(saved["transliteration"])
        self.assertEqual(saved["kannada_anuvada"], "ಕರಡು ಅನುವಾದ")
        with self.session() as db:
            self.assertEqual(db.query(Tippani).one().english_translation, "Already reviewed.")
            self.assertFalse(db.query(Tippani).one().word_meanings)
        with patch.object(enrich, "urlopen") as api, redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(args + ["--resume"]), 0)
        api.assert_not_called()
        with self.assertRaisesRegex(ValueError, "full mode"):
            enrich.main(args + ["--resume", "--tippani-mode", "full"])

    def test_key_terms_validation_and_existing_words_require_full_mode(self):
        source = {"kind": "tippani", "number": "1", "grantha_name": "Test",
                  "parent_id": 1, "word_meanings": [], "_tippani_mode": "key-terms",
                  "english_translation": "existing"}
        valid = {pattern["id"] for pattern in self.patterns}
        result = self.key_terms_result()
        result["word_meanings"].pop()
        with self.assertRaisesRegex(ValueError, "5–12"):
            enrich.normalize_result(result, source, valid)
        result = self.key_terms_result()
        result["word_meanings"][0]["pattern_ids"] = ["invalid"]
        with self.assertRaisesRegex(ValueError, "pattern_ids"):
            enrich.normalize_result(result, source, valid)
        source["word_meanings"] = [{"word": "agnim", "meaning": "fire"}]
        self.assertFalse(enrich.key_terms_mode(source))
        with self.assertRaisesRegex(ValueError, "padaccheda"):
            enrich.normalize_result(result, source, valid)

    def test_full_prompt_and_draft_preserve_existing_translations(self):
        source = {
            "kind": "shloka", "number": "1", "grantha_name": "Test",
            "parent_id": None, "original_text": "अग्निम्",
            "word_meanings": [{"word": "agnim", "meaning": "fire"}],
            "english_translation": "Reviewed", "kannada_anuvada": "",
            "transliteration": "reviewed iast",
        }
        prompt = enrich.build_prompt(source, self.patterns)
        self.assertIn("Provide these missing translations as non-empty strings: kannada_anuvada", prompt)
        draft = self.response_result()
        draft.update(english_translation="replacement", kannada_anuvada="ಕರಡು")
        result = enrich.normalize_result(draft, source, {p["id"] for p in self.patterns})["record"]
        self.assertNotIn("english_translation", result)
        self.assertNotIn("transliteration", result)
        self.assertEqual(result["kannada_anuvada"], "ಕರಡು")
        self.assertIn("kannada_transliteration", result)

    def test_batch_submit_and_collect_validates_each_item(self):
        self.add_shlokas(2)
        requests = []
        job_url = "https://generativelanguage.googleapis.com/v1beta/batches/job123"
        def fake_api(request, timeout):
            requests.append(request)
            if request.get_method() == "POST":
                return FakeResponse({"name": "batches/job123"})
            self.assertEqual(request.full_url, job_url)
            good = self.response_result()
            bad = self.response_result(meaning="changed")
            def response(value):
                return {"response": {"candidates": [{"content": {"parts": [
                    {"text": json.dumps(value, ensure_ascii=False)}
                ]}}]}}
            return FakeResponse({"done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"},
                                 "response": {"inlinedResponses": {"inlinedResponses": [
                                     response(good), response(bad), {"error": {"message": "failed"}}
                                 ]}}})
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(enrich.main(["--batch", "--type", "shloka", "--limit", "1",
                                          "--database", str(self.database), "--out", str(self.output)]), 0)
            paths = list((Path(self.directory.name) / "tmp").glob("batch_*.json"))
            self.assertEqual(len(paths), 1)
            manifest = json.loads(paths[0].read_text(encoding="utf-8"))
            self.assertEqual(manifest["job_name"], "batches/job123")
            self.assertEqual([item["id"] for item in manifest["records"]], [1, 2, 3])
            self.assertEqual(enrich.main(["--collect", "batches/job123",
                                          "--database", str(self.database)]), 1)
        payload = json.loads(requests[0].data)
        items = payload["batch"]["input_config"]["requests"]["requests"]
        self.assertEqual(len(items), 3)
        self.assertEqual([item["metadata"]["key"] for item in items],
                         ["shloka-1", "shloka-2", "shloka-3"])
        self.assertTrue(all(item["request"]["generationConfig"]["responseMimeType"] == "application/json"
                            for item in items))
        self.assertEqual([entry["record_id"] for entry in json.loads(
            self.output.read_text(encoding="utf-8"))], [1])
        self.assertIn("Failed record IDs: 2, 3", errors.getvalue())
        with self.session() as db:
            self.assertTrue(all(not row.padaccheda for row in db.query(Shloka).all()))

    def test_batch_pending_and_changed_source_never_accepts_stale_draft(self):
        envelope = {"response": {"candidates": [{"content": {"parts": [
            {"text": json.dumps(self.response_result())}
        ]}}]}}
        responses = [
            FakeResponse({"name": "batches/abc"}),
            FakeResponse({"done": False}),
            FakeResponse({"done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"},
                          "response": {"inlinedResponses": {"inlinedResponses": [envelope]}}}),
        ]
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=responses), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(enrich.main(["--batch", "--database", str(self.database),
                                          "--out", str(self.output)]), 0)
            path = next((Path(self.directory.name) / "tmp").glob("batch_*.json"))
            self.assertEqual(enrich.main(["--collect", str(path), "--poll-timeout", "0"]), 0)
            self.assertFalse(self.output.exists())
            with self.session() as db:
                db.query(Shloka).one().original_text = "Changed source"
                db.commit()
            self.assertEqual(enrich.main(["--collect", str(path)]), 1)
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8")), [])
        self.assertIn("Source record changed", errors.getvalue())

    def test_batch_tippani_mode_and_populated_translation(self):
        with self.session() as db:
            db.query(Tippani).one().english_translation = "Existing meaning"
            db.commit()
        draft = self.key_terms_result()
        result = {"response": {"candidates": [{"content": {"parts": [
            {"text": json.dumps(draft, ensure_ascii=False)}
        ]}}]}}
        responses = [
            FakeResponse({"name": "batches/tippani"}),
            FakeResponse({"done": False, "metadata": {"state": "BATCH_STATE_SUCCEEDED"},
                          "response": {"inlinedResponses": {"inlinedResponses": [result]}}}),
        ]
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=responses) as api, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(["--batch", "--type", "tippani",
                                          "--database", str(self.database), "--out", str(self.output)]), 0)
            path = next((Path(self.directory.name) / "tmp").glob("batch_*.json"))
            self.assertEqual(enrich.main(["--collect", str(path)]), 0)
        item = json.loads(api.call_args_list[0].args[0].data)["batch"]["input_config"]["requests"]["requests"][0]
        prompt = item["request"]["contents"][0]["parts"][0]["text"]
        self.assertIn("5–12 key", prompt)
        self.assertNotIn('"english_translation": "..."', prompt)
        saved = json.loads(self.output.read_text(encoding="utf-8"))[0]
        self.assertNotIn("english_translation", saved)
        self.assertNotIn("padaccheda", saved)
        self.assertEqual(saved["enrichment_mode"], "key-terms")

    def test_batch_poll_reports_every_state_and_terminal_failures(self):
        terminal_states = [f"{prefix}_STATE_{suffix}"
                           for prefix in ("JOB", "BATCH")
                           for suffix in ("FAILED", "CANCELLED", "EXPIRED")]
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=FakeResponse({"name": "batches/abc"})), \
             redirect_stdout(io.StringIO()):
            enrich.main(["--batch", "--database", str(self.database), "--out", str(self.output)])
        path = next((Path(self.directory.name) / "tmp").glob("batch_*.json"))
        for state in terminal_states:
            with self.subTest(state=state):
                stdout = io.StringIO()
                with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
                     patch.object(enrich, "batch_http", return_value={
                         "done": False, "metadata": {"state": state}
                     }) as fetch, redirect_stdout(stdout):
                    with self.assertRaisesRegex(RuntimeError, state):
                        enrich.main(["--collect", str(path), "--poll-timeout", "0"])
                self.assertEqual(fetch.call_count, 1)
                self.assertIn(f"[Poll] batches/abc -> {state}", stdout.getvalue())
        self.assertFalse(self.output.exists())

    def test_batch_poll_reports_each_running_and_success_response(self):
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=FakeResponse({"name": "batches/abc"})), \
             redirect_stdout(io.StringIO()):
            enrich.main(["--batch", "--database", str(self.database), "--out", str(self.output)])
        path = next((Path(self.directory.name) / "tmp").glob("batch_*.json"))
        envelope = {"response": {"candidates": [{"content": {"parts": [
            {"text": json.dumps(self.response_result())}
        ]}}]}}
        states = [
            {"done": False, "metadata": {"state": "BATCH_STATE_RUNNING"}},
            {"done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"},
             "response": {"inlinedResponses": {"inlinedResponses": [envelope]}}},
        ]
        stdout = io.StringIO()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "batch_http", side_effect=states), \
             patch.object(enrich.time, "sleep"), redirect_stdout(stdout):
            self.assertEqual(enrich.main(["--collect", str(path)]), 0)
        polls = [line for line in stdout.getvalue().splitlines() if line.startswith("[Poll]")]
        self.assertEqual(len(polls), 2)
        self.assertIn("BATCH_STATE_RUNNING", polls[0])
        self.assertIn("JOB_STATE_SUCCEEDED", polls[1])

    def test_batch_rejects_bad_response_count_and_existing_output(self):
        responses = [
            FakeResponse({"name": "batches/abc"}),
            FakeResponse({"done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"},
                          "response": {"inlinedResponses": {"inlinedResponses": []}}}),
        ]
        with patch.object(enrich, "ROOT", Path(self.directory.name)), \
             patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=responses), redirect_stdout(io.StringIO()):
            enrich.main(["--batch", "--database", str(self.database), "--out", str(self.output)])
            path = next((Path(self.directory.name) / "tmp").glob("batch_*.json"))
            with self.assertRaisesRegex(ValueError, "count"):
                enrich.main(["--collect", str(path)])
            self.assertFalse(self.output.exists())
            self.output.write_text("existing", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                enrich.main(["--collect", str(path)])
            self.assertEqual(self.output.read_text(encoding="utf-8"), "existing")

    def add_shlokas(self, count, *, enriched=False):
        with self.session() as db:
            grantha = db.query(Grantha).filter_by(id=1).one()
            for number in range(2, count + 2):
                grantha.shlokas.append(Shloka(
                    shloka_number=str(number), original_text="अग्निम्",
                    padaccheda="split" if enriched else "",
                    word_meanings=[{
                        "word": "agnim", "script_word": "ಅಗ್ನಿಮ್",
                        "meaning": "fire",
                        **({"root": "अग्नि", "grammar": "accusative"} if enriched else {}),
                    }],
                ))
            db.commit()

    def chunk_response(self, ids):
        result = {"records": [
            {"record_id": record_id, "draft": self.response_result()}
            for record_id in reversed(ids)
        ]}
        return FakeResponse({"candidates": [{"content": {"parts": [
            {"text": json.dumps(result, ensure_ascii=False)}
        ]}}]})

    def chunk_ids(self, request):
        data = json.loads(request.data.decode("utf-8"))
        prompt = data["contents"][0]["parts"][0]["text"]
        return [int(value) for value in re.findall(r"RECORD ID (\d+):", prompt)]

    def test_status_is_read_only_and_never_calls_gemini(self):
        with patch.object(enrich, "call_gemini", side_effect=AssertionError("API called")):
            output = io.StringIO()
            with redirect_stdout(output):
                result = enrich.main(["--status", "--database", str(self.database)])
        self.assertEqual(result, 0)
        text = output.getvalue()
        self.assertIn("Test Stotra", text)
        self.assertIn("0/1", text)
        with self.session() as db:
            self.assertEqual(db.query(Grantha).count(), 1)

    def test_only_missing_selection_skips_complete_and_force_includes(self):
        records = [
            {"id": 1, "padaccheda": "", "word_meanings": []},
            {"id": 2, "padaccheda": "split", "word_meanings": [
                {"root": "अग्नि", "grammar": "Accusative"},
            ]},
            {"id": 3, "padaccheda": "split", "word_meanings": []},
        ]
        self.assertEqual(
            [row["id"] for row in enrich.select_targets(records, limit=5)], [1, 3]
        )
        self.assertEqual(
            [row["id"] for row in enrich.select_targets(records, force=True, limit=2)],
            [1, 2],
        )

    def test_validation_requires_three_scripts_valid_patterns_and_unchanged_meanings(self):
        source = {
            "kind": "shloka", "number": "1", "grantha_name": "Test Stotra",
            "register": "stotra", "parent_id": None,
            "word_meanings": [{"word": "agnim", "meaning": "fire"}],
        }
        ids = {pattern["id"] for pattern in self.patterns}
        normalized = enrich.normalize_result(self.response_result(), source, ids)
        self.assertIn("Devanagari:\nअग्निम्", normalized["record"]["padaccheda"])
        self.assertIn("Kannada:\nಅಗ್ನಿಮ್", normalized["record"]["padaccheda"])
        self.assertEqual(normalized["record"]["word_meanings"][0]["meaning"], "fire")
        with self.assertRaisesRegex(ValueError, "pattern_ids"):
            enrich.normalize_result(
                self.response_result(pattern_ids=["unknown_rule"]), source, ids
            )
        with self.assertRaisesRegex(ValueError, "meaning changed"):
            enrich.normalize_result(
                self.response_result(meaning="flame"), source, ids
            )
        invalid_scripts = self.response_result()
        invalid_scripts["padaccheda"].pop("kannada")
        with self.assertRaisesRegex(ValueError, "Kannada"):
            enrich.normalize_result(invalid_scripts, source, ids)

    def test_existing_word_is_restored_only_with_matching_count_and_meaning(self):
        source = {
            "kind": "shloka", "number": "1", "grantha_name": "Test Stotra",
            "parent_id": None,
            "word_meanings": [{"word": "agniṁ!", "meaning": "fire"}],
        }
        ids = {pattern["id"] for pattern in self.patterns}
        draft = self.response_result()
        draft["word_meanings"][0]["word"] = "AGNIM"
        result = enrich.normalize_result(draft, source, ids)
        self.assertEqual(result["record"]["word_meanings"][0]["word"], "agniṁ!")
        self.assertEqual(draft["word_meanings"][0]["word"], "AGNIM")
        self.assertIn("Restored existing word 1", result["review_notes"][0])
        draft["word_meanings"][0]["word"] = "agnina"
        with self.assertRaisesRegex(ValueError, "word changed"):
            enrich.normalize_result(draft, source, ids)
        draft["word_meanings"][0]["word"] = "AGNIM"
        draft["word_meanings"].append(dict(draft["word_meanings"][0]))
        with self.assertRaisesRegex(ValueError, "word count"):
            enrich.normalize_result(draft, source, ids)
        draft["word_meanings"].pop()
        draft["word_meanings"][0]["meaning"] = "flame"
        with self.assertRaisesRegex(ValueError, "meaning changed"):
            enrich.normalize_result(draft, source, ids)
        source["word_meanings"] = []
        self.assertEqual(len(enrich.normalize_result(draft, source, ids)["record"]["word_meanings"]), 1)

    def test_all_chunks_merge_by_id_ignore_limit_and_run_real_dry_run(self):
        self.add_shlokas(5)
        def fake_api(request, timeout):
            return self.chunk_response(self.chunk_ids(request))
        checks = []
        real_dry_run = enrich.dry_run_insert_records
        def dry_run(path, database):
            checks.append([item["number"] for item in json.loads(path.read_text(encoding="utf-8"))])
            return real_dry_run(path, database)
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api) as api, \
             patch.object(enrich, "dry_run_insert_records", side_effect=dry_run):
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = enrich.main([
                    "--all", "--grantha", "1", "--limit", "1", "--chunk-size", "2",
                    "--database", str(self.database), "--out", str(self.output),
                ])
        self.assertEqual(code, 0)
        self.assertEqual(api.call_count, 3)
        self.assertEqual([self.chunk_ids(call.args[0]) for call in api.call_args_list],
                         [[1, 2], [3, 4], [5, 6]])
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual([item["number"] for item in saved], ["1", "2", "3", "4", "5", "6"])
        for expected in (["1", "2"], ["3", "4"], ["5", "6"]):
            self.assertIn(expected, checks)
        self.assertIn(["1", "2", "3", "4", "5", "6"], checks)
        self.assertIn("[Chunk 3/3] Drafted 2 records", stdout.getvalue())
        self.assertIn("Dry run only", stdout.getvalue())
        with self.session() as db:
            self.assertTrue(all(not row.padaccheda for row in db.query(Shloka).all()))

    def test_all_retries_once_and_preserves_partial_file_on_failure(self):
        self.add_shlokas(4)
        calls = []
        def fake_api(request, timeout):
            ids = self.chunk_ids(request)
            calls.append(ids)
            if ids == [3, 4]:
                raise OSError("offline")
            return self.chunk_response(ids)
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            code = enrich.main([
                "--all", "--chunk-size", "2", "--database", str(self.database),
                "--out", str(self.output),
            ])
        self.assertEqual(code, 1)
        self.assertEqual(calls, [[1, 2], [3, 4], [3, 4], [5]])
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual([item["number"] for item in saved], ["1", "2", "5"])
        self.assertIn("record IDs: 3, 4", stderr.getvalue())
        self.assertIn("Failed record IDs: 3, 4", stderr.getvalue())
        self.assertIn("Dry run only", stdout.getvalue())

    def test_timeout_and_retry_backoff(self):
        response = self.chunk_response([1])
        errors = [
            TimeoutError("read timed out"),
            HTTPError("https://example.test", 429, "busy", {}, io.BytesIO(b"rate limit")),
            response,
        ]
        with patch.object(enrich, "urlopen", side_effect=errors) as api, \
             patch.object(enrich.time, "sleep") as sleep, redirect_stderr(io.StringIO()):
            result = enrich.call_gemini("prompt", "model", "key", 47)
        self.assertIn("records", result)
        self.assertEqual([call.kwargs["timeout"] for call in api.call_args_list], [47, 47, 47])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])
        with patch.object(enrich, "urlopen", side_effect=URLError(TimeoutError("timeout"))) as api, \
             patch.object(enrich.time, "sleep"), redirect_stderr(io.StringIO()):
            with self.assertRaises(enrich.TransientGeminiError):
                enrich.call_gemini("prompt", "model", "key")
        self.assertEqual(api.call_count, 3)
        self.assertTrue(all(call.kwargs["timeout"] == 180 for call in api.call_args_list))
        with patch.object(enrich, "urlopen", side_effect=[
                HTTPError("https://example.test", 503, "busy", {}, io.BytesIO(b"busy")),
                self.chunk_response([1])]) as api, \
             patch.object(enrich.time, "sleep"), redirect_stderr(io.StringIO()):
            enrich.call_gemini("prompt", "model", "key")
        self.assertEqual(api.call_count, 2)

    def test_cli_passes_timeout_and_word_budget(self):
        self.add_shlokas(3)
        with self.session() as db:
            for row, text in zip(db.query(Shloka).order_by(Shloka.id),
                                 ["one two", "one", "one two three four", "one"]):
                row.original_text = text
            db.commit()
        def fake_api(request, timeout):
            return self.chunk_response(self.chunk_ids(request))
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api) as api, \
             redirect_stdout(io.StringIO()):
            code = enrich.main(["--all", "--timeout", "47", "--max-words-per-chunk", "3",
                                "--database", str(self.database), "--out", str(self.output)])
        self.assertEqual(code, 0)
        self.assertEqual([self.chunk_ids(call.args[0]) for call in api.call_args_list],
                         [[1, 2], [3], [4]])
        self.assertTrue(all(call.kwargs["timeout"] == 47 for call in api.call_args_list))

    def test_invalid_operational_flags_are_rejected(self):
        for args in (["--timeout", "0"], ["--workers", "0"], ["--workers", "7"],
                     ["--max-words-per-chunk", "-1"], ["--resume"],
                     ["--workers", "2"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    enrich.main(args)
                self.assertEqual(error.exception.code, 2)

    def test_parallel_chunks_checkpoint_and_order(self):
        self.add_shlokas(2)
        second_saved = threading.Event()
        snapshots = []
        checkpoint = enrich.checkpoint_drafts
        def fake_api(request, timeout):
            ids = self.chunk_ids(request)
            if ids == [1] and not second_saved.wait(10):
                raise RuntimeError("concurrent chunk did not finish")
            return self.chunk_response(ids)
        def save(path, records):
            checkpoint(path, records)
            snapshots.append([row["record_id"] for row in records])
            if 2 in snapshots[-1]:
                second_saved.set()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             patch.object(enrich, "checkpoint_drafts", side_effect=save), \
             redirect_stdout(io.StringIO()):
            code = enrich.main(["--all", "--chunk-size", "1", "--workers", "2",
                                "--timeout", "47", "--database", str(self.database),
                                "--out", str(self.output)])
        self.assertEqual(code, 0)
        self.assertNotIn(1, snapshots[0])
        self.assertEqual(len(snapshots), 3)
        self.assertEqual([row["record_id"] for row in json.loads(
            self.output.read_text(encoding="utf-8"))], [1, 2, 3])

    def test_word_budget_packs_consecutive_records_including_oversize(self):
        records = [{"id": number, "original_text": text} for number, text in enumerate(
            ["one two", "one", "one two three four five", "one two", "one two"], 1)]
        chunks = enrich.pack_chunks(records, 3, 3)
        self.assertEqual([[r["id"] for r in chunk] for chunk in chunks],
                         [[1, 2], [3], [4], [5]])
        self.assertEqual([len(c) for c in enrich.pack_chunks(records, 3, 0)], [3, 2])

    def test_resume_legacy_file_skips_saved_and_keeps_order_with_force(self):
        self.add_shlokas(2)
        def fake_api(request, timeout):
            ids = self.chunk_ids(request)
            if ids == [2]:
                raise OSError("offline")
            return self.chunk_response(ids)
        args = ["--all", "--chunk-size", "1", "--database", str(self.database),
                "--out", str(self.output)]
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(enrich.main(args), 1)
        legacy = json.loads(self.output.read_text(encoding="utf-8"))
        for entry in legacy:
            entry.pop("record_id")
        self.output.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=self.chunk_response([2])) as api, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(args + ["--resume", "--force"]), 0)
        self.assertEqual(self.chunk_ids(api.call_args.args[0]), [2])
        self.assertEqual([row["number"] for row in json.loads(
            self.output.read_text(encoding="utf-8"))], ["1", "2", "3"])
        with patch.dict("os.environ", {}, clear=True), patch.object(enrich, "load_local_env"), \
             patch.object(enrich, "urlopen") as api, redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(args + ["--resume"]), 0)
        api.assert_not_called()

    def test_resume_rejects_mismatched_ids_and_duplicate_drafts(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=self.chunk_response([1])), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main(["--all", "--database", str(self.database),
                                          "--out", str(self.output)]), 0)
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        saved[0]["record_id"] = 99
        self.output.write_text(json.dumps(saved), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            enrich.main(["--all", "--resume", "--database", str(self.database),
                         "--out", str(self.output)])
        saved[0]["record_id"] = 1
        self.output.write_text(json.dumps(saved * 2), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            enrich.main(["--all", "--resume", "--database", str(self.database),
                         "--out", str(self.output)])

    def test_all_retry_success_and_existing_output_protection(self):
        self.add_shlokas(1)
        response = self.chunk_response([1, 2])
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=[OSError("offline"), response]) as api, \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = enrich.main([
                "--all", "--database", str(self.database), "--out", str(self.output),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(api.call_count, 2)
        before = self.output.read_bytes()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen") as api:
            with self.assertRaises(FileExistsError):
                enrich.main(["--all", "--database", str(self.database),
                             "--out", str(self.output)])
            api.assert_not_called()
        self.assertEqual(before, self.output.read_bytes())

    def test_all_respects_grantha_and_force_selection(self):
        self.add_shlokas(1, enriched=True)
        with self.session() as db:
            db.add(Grantha(grantha_name="Other", shlokas=[Shloka(
                shloka_number="1", original_text="अग्निम्",
                word_meanings=[{"word": "agnim", "script_word": "ಅಗ್ನಿಮ्", "meaning": "fire"}],
            )]))
            db.commit()
        def fake_api(request, timeout):
            return self.chunk_response(self.chunk_ids(request))
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api) as api, \
             redirect_stdout(io.StringIO()):
            args = ["--all", "--grantha", "1", "--database", str(self.database)]
            self.assertEqual(enrich.main(args + ["--out", str(self.output)]), 0)
            self.assertEqual(self.chunk_ids(api.call_args.args[0]), [1])
            forced = self.output.with_name("forced.json")
            self.assertEqual(enrich.main(args + ["--force", "--out", str(forced)]), 0)
            self.assertEqual(self.chunk_ids(api.call_args.args[0]), [1, 2])

    def test_all_without_matches_needs_no_api_key_or_output(self):
        with patch.dict("os.environ", {}, clear=True), \
             patch.object(enrich, "load_local_env"), \
             patch.object(enrich, "urlopen") as api, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(enrich.main([
                "--all", "--grantha", "99", "--database", str(self.database),
                "--out", str(self.output),
            ]), 0)
        api.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_invalid_chunk_dry_run_is_retried_and_not_checkpointed(self):
        self.add_shlokas(2)
        calls = []

        def fake_api(request, timeout):
            ids = self.chunk_ids(request)
            calls.append(ids)
            return self.chunk_response(ids)

        real_dry_run = enrich.dry_run_insert_records
        checks = []

        def dry_run(path, database):
            numbers = [item["number"] for item in json.loads(path.read_text(encoding="utf-8"))]
            checks.append(numbers)
            if "2" in numbers:
                raise RuntimeError("insert rejected")
            return real_dry_run(path, database)

        stderr = io.StringIO()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             patch.object(enrich, "dry_run_insert_records", side_effect=dry_run), \
             redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            code = enrich.main(["--all", "--chunk-size", "1",
                                "--database", str(self.database), "--out", str(self.output)])
        self.assertEqual(code, 1)
        self.assertEqual(calls, [[1], [2], [2], [3]])
        self.assertEqual([item["number"] for item in json.loads(
            self.output.read_text(encoding="utf-8"))], ["1", "3"])
        self.assertIn(["2"], checks)
        self.assertIn("record IDs: 2", stderr.getvalue())

    def test_chunk_size_defaults_by_record_type(self):
        for kind, expected in (("shloka", 5), ("teeka", 3), ("tippani", 3)):
            with self.subTest(kind=kind):
                args = enrich.build_parser().parse_args(["--type", kind])
                self.assertEqual(enrich.chunk_size_for(args), expected)
                args = enrich.build_parser().parse_args(["--type", kind, "--chunk-size", "7"])
                self.assertEqual(enrich.chunk_size_for(args), 7)

    def test_teeka_and_tippani_default_chunks_use_three_records(self):
        with self.session() as db:
            shloka = db.query(Shloka).one()
            teeka = shloka.teekas[0]
            for number in range(2, 5):
                shloka.teekas.append(Teeka(teeka_number=str(number), original_text="टीका"))
                teeka.tippani_list.append(Tippani(
                    tippani_number=str(number), original_text="टिप्पणी",
                ))
            db.commit()
        def fake_api(request, timeout):
            return self.chunk_response(self.chunk_ids(request))
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api) as api, \
             redirect_stdout(io.StringIO()):
            for kind in ("teeka", "tippani"):
                with self.subTest(kind=kind):
                    api.reset_mock()
                    output = self.output.with_name(f"{kind}.json")
                    self.assertEqual(enrich.main([
                        "--all", "--type", kind, "--grantha", "1",
                        *(["--tippani-mode", "full"] if kind == "tippani" else []),
                        "--database", str(self.database), "--out", str(output),
                    ]), 0)
                    self.assertEqual([len(self.chunk_ids(call.args[0]))
                                      for call in api.call_args_list], [3, 1])
                    self.assertEqual(len(json.loads(output.read_text(encoding="utf-8"))), 4)

    def test_bad_pattern_in_chunk_retries_without_saving_chunk(self):
        self.add_shlokas(1)
        attempts = []
        def fake_api(request, timeout):
            ids = self.chunk_ids(request)
            attempts.append(ids)
            if ids == [2]:
                result = self.response_result(pattern_ids=["nonexistent"])
                return FakeResponse({"candidates": [{"content": {"parts": [{
                    "text": json.dumps({"records": [{"record_id": 2, "draft": result}]})
                }]}}]})
            return self.chunk_response(ids)
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", side_effect=fake_api), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = enrich.main(["--all", "--chunk-size", "1",
                                "--database", str(self.database), "--out", str(self.output)])
        self.assertEqual(code, 1)
        self.assertEqual(attempts, [[1], [2], [2]])
        self.assertEqual([r["number"] for r in json.loads(
            self.output.read_text(encoding="utf-8"))], ["1"])

    def test_chunk_rejects_duplicate_missing_and_unexpected_ids(self):
        sources = [
            {"id": 1, "kind": "shloka", "number": "1",
             "grantha_name": "Test", "parent_id": None, "word_meanings": []},
            {"id": 2, "kind": "shloka", "number": "2",
             "grantha_name": "Test", "parent_id": None, "word_meanings": []},
        ]
        valid = {pattern["id"] for pattern in self.patterns}
        entry = {"record_id": 1, "draft": self.response_result()}
        for records in ([entry], [entry, entry],
                        [entry, {"record_id": 3, "draft": self.response_result()}]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                enrich.normalize_chunk({"records": records}, sources, valid)

    def test_mocked_gemini_response_and_insert_workflow_dry_run(self):
        result = self.response_result()
        envelope = {"candidates": [{"content": {"parts": [
            {"text": json.dumps(result, ensure_ascii=False)}
        ]}}]}
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(enrich, "urlopen", return_value=FakeResponse(envelope)) as request:
            output = io.StringIO()
            with redirect_stdout(output):
                result_code = enrich.main([
                    "--type", "shloka", "--grantha", "1", "--limit", "1",
                    "--database", str(self.database), "--out", str(self.output),
                ])
        self.assertEqual(result_code, 0)
        sent = json.loads(request.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(
            sent["generationConfig"]["responseMimeType"], "application/json"
        )
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["word_meanings"][0]["meaning"], "fire")
        self.assertIn("Dry run only", output.getvalue())
        self.assertIn("./scripts/publish.sh --apply", output.getvalue())
        with self.session() as db:
            self.assertEqual(db.query(Shloka).one().padaccheda, "")

    def test_tippani_selection_uses_parent_grantha_and_metadata(self):
        import sqlite3
        with sqlite3.connect(enrich.database_uri(self.database), uri=True) as db:
            db.row_factory = sqlite3.Row
            records = enrich.fetch_records(db, "tippani", grantha_id=1)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["kind"], "tippani")
        self.assertEqual(records[0]["grantha_name"], "Test Stotra")
        self.assertEqual(records[0]["parent_id"], 1)


if __name__ == "__main__":
    unittest.main()
