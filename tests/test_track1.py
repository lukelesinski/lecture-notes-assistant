"""Track 1 checks: Azure call contract, precise evidence, and insufficient input."""

import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from azure.core.exceptions import HttpResponseError
from fastapi.testclient import TestClient

from errors import AppError
import main
from source_study_guide import make_source_study_guide, sentence_ranges
from summary_service import summarize_transcript


def fixture():
    return json.loads((Path(__file__).resolve().parents[1] / "checkpoint-response.json").read_text())


def selected_summary(text):
    sentences = sentence_ranges(text)
    return {"status": "ready", "provider": "Azure AI Language", "method": "extractive",
            "sentences": [sentences[i] for i in (1, 3, 6)], "message": "Offline summary fixture"}


class SourceStudyGuideTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.transcription = self.data["transcription"]
        self.text = self.transcription["transcript"]
        self.guide = make_source_study_guide(self.text, self.data["analysis"]["key_terms"],
                     selected_summary(self.text), self.transcription["segments"])

    def test_selected_notes_and_all_evidence_match_actual_transcript(self):
        self.assertEqual(len(self.guide["note_items"]), 3)
        self.assertLess(len(" ".join(self.guide["notes"])), len(self.text))
        for item in self.guide["note_items"] + self.guide["glossary"] + self.guide["quiz"]:
            source = item["source"]
            self.assertEqual(self.text[source["start_char"]:source["end_char"]], source["excerpt"])
            self.assertGreaterEqual(source["start_seconds"], 0)
            self.assertLessEqual(source["end_seconds"], self.transcription["duration_seconds"])
        self.assertGreater(self.guide["source_link_count"], 3)

    def test_questions_are_distinct_and_use_explicit_definitions_and_conditions(self):
        quiz = self.guide["quiz"]
        self.assertEqual(len(quiz), 3)
        self.assertEqual(len({q["source"]["start_char"] for q in quiz}), 3)
        self.assertFalse(any("_____" in q["question"] for q in quiz))
        definition = next(q for q in quiz if q["kind"] == "definition")
        self.assertIn("sampling weight", definition["question"].lower())
        self.assertIn(definition["answer"], definition["source_excerpt"])
        explanation = next(q for q in quiz if q["kind"] == "explanation")
        self.assertTrue(explanation["question"].startswith("When"))
        self.assertIn(explanation["answer"], explanation["source_excerpt"])

    def test_glossary_definitions_are_not_invented_for_context_only_terms(self):
        entry = next(item for item in self.guide["glossary"] if item["term"] == "sampling weight")
        self.assertTrue(entry["definition"])
        self.assertIn(entry["definition"], entry["source_excerpt"])
        contextual = next(item for item in self.guide["glossary"] if item["term"] == "stratified sampling")
        self.assertIsNone(contextual["definition"])
        self.assertNotIn("Today we are discussing", contextual["source_excerpt"])

    def test_missing_word_timestamps_fall_back_to_containing_segment(self):
        segments = copy.deepcopy(self.transcription["segments"])
        for segment in segments:
            segment["words"] = []
        guide = make_source_study_guide(self.text, self.data["analysis"]["key_terms"], selected_summary(self.text), segments)
        self.assertTrue(all(item["source"]["timing_precision"] == "segment" for item in guide["note_items"]))

    def test_unicode_source_offsets_stay_exact(self):
        text = "🎓 Sampling uses random selection. A stratum is a population subgroup."
        selected = sentence_ranges(text)[1]
        guide = make_source_study_guide(text, ["stratum"], {"status": "ready", "sentences": [selected]},
                  [{"text": text, "offset": 3, "duration": 12, "words": []}])
        source = guide["note_items"][0]["source"]
        self.assertEqual(text[source["start_char"]:source["end_char"]], selected["text"])
        self.assertEqual(source["start_seconds"], 3)

    def test_short_input_is_honestly_limited(self):
        summary = {"status": "insufficient_material", "sentences": []}
        guide = make_source_study_guide("Sampling matters.", ["Sampling"], summary, [])
        self.assertNotEqual(guide["quiz_status"], "ready")
        self.assertLess(len(guide["quiz"]), 3)
        self.assertEqual(guide["source_link_count"], 0)


class SummaryServiceTests(unittest.TestCase):
    def test_uses_azure_extractive_action_and_unicode_source_offsets(self):
        from azure.ai.textanalytics import TextAnalyticsClient
        text = fixture()["transcription"]["transcript"]
        selected = selected_summary(text)["sentences"]
        result = SimpleNamespace(is_error=False, sentences=[SimpleNamespace(**item, rank_score=.9) for item in selected])
        with patch.dict(os.environ, {"AZURE_LANGUAGE_KEY": "offline-test", "AZURE_LANGUAGE_ENDPOINT": "https://example.test"}), \
             patch("azure.ai.textanalytics.TextAnalyticsClient") as client:
            job = client.return_value.__enter__.return_value.begin_analyze_actions
            job.return_value.result.return_value = [[result]]
            response = summarize_transcript(text)
        self.assertEqual(response["status"], "ready")
        action = job.call_args.kwargs["actions"][0]
        self.assertEqual(action.max_sentence_count, 3)
        self.assertEqual(action.string_index_type, "UnicodeCodePoint")
        self.assertTrue(action.disable_service_logs)

    def test_short_input_skips_the_azure_call(self):
        with patch("azure.ai.textanalytics.TextAnalyticsClient") as client:
            result = summarize_transcript("A very short lecture.")
        client.assert_not_called()
        self.assertEqual(result["status"], "insufficient_material")

    def test_bad_offsets_are_rejected_instead_of_making_wrong_source_links(self):
        text = fixture()["transcription"]["transcript"]
        result = SimpleNamespace(is_error=False, sentences=[SimpleNamespace(text="Unsupported sentence.", offset=0, length=21, rank_score=.9)])
        with patch.dict(os.environ, {"AZURE_LANGUAGE_KEY": "offline-test", "AZURE_LANGUAGE_ENDPOINT": "https://example.test"}), \
             patch("azure.ai.textanalytics.TextAnalyticsClient") as client:
            client.return_value.__enter__.return_value.begin_analyze_actions.return_value.result.return_value = [[result]]
            with self.assertRaises(AppError) as raised:
                summarize_transcript(text)
        self.assertEqual(raised.exception.status_code, 502)

    def test_failed_azure_summary_fails_the_request_instead_of_returning_local_notes(self):
        data = fixture()
        with patch.dict(os.environ, {name: "offline-test" for name in main.SETTINGS}), \
             patch("main.transcribe_upload", return_value=data["transcription"]), \
             patch("main.analyze_text", return_value=data["analysis"]), \
             patch("main.summarize_transcript", side_effect=AppError(502, "Summary unavailable")), \
             patch("main.synthesize_summary") as tts:
            response = TestClient(main.app).post("/lecture-notes", files={"audio": ("test.wav", b"audio", "audio/wav")})
        self.assertEqual(response.status_code, 502)
        tts.assert_not_called()

    def test_live_response_contract_includes_new_feature_metrics_and_source_links(self):
        data = fixture()
        with patch.dict(os.environ, {name: "offline-test" for name in main.SETTINGS}), \
             patch("main.transcribe_upload", return_value=data["transcription"]), \
             patch("main.analyze_text", return_value=data["analysis"]), \
             patch("main.summarize_transcript", return_value=selected_summary(data["transcription"]["transcript"])), \
             patch("main.synthesize_summary", return_value={"character_count": 100, "text": "recap", "audio_base64": "bXAz", "mime_type": "audio/mpeg"}):
            response = TestClient(main.app).post("/lecture-notes", files={"audio": ("test.wav", b"audio", "audio/wav")})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["study_guide"]["summary"]["status"], "ready")
        self.assertEqual(body["metrics"]["study_guide_note_count"], 3)
        self.assertGreater(body["metrics"]["study_guide_source_link_count"], 0)
        self.assertIn("study_guide_summary_ms", body["metrics"])


if __name__ == "__main__":
    unittest.main()
