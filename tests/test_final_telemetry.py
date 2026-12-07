"""Final Part G summaries: real samples, bounded history, and content-free recaps."""

from collections import Counter, deque
import unittest
from unittest.mock import patch

import telemetry
from speech_output import recap_text


class SummaryTests(unittest.TestCase):
    def setUp(self):
        replacements = {"_totals": {"requests": 0, "succeeded": 0, "failed": 0},
                        "_sums": {}, "_counts": {}, "_minimums": {}, "_sentiments": Counter(),
                        "_calls": deque(maxlen=1000), "_latest": None}
        for name, value in replacements.items():
            item = patch.object(telemetry, name, value)
            item.start()
            self.addCleanup(item.stop)
        item = patch.object(telemetry, "record_metric")
        item.start()
        self.addCleanup(item.stop)

    def test_empty_session_reports_unknown_statistics(self):
        result = telemetry.session_summary()
        self.assertEqual(result["total_calls"], 0)
        for name in ("avg_confidence", "min_confidence", "p95_stt_ms"):
            self.assertIsNone(result[name])
        self.assertEqual(result["calls"], [])

    def test_statistics_include_measured_failures_without_zero_confidence_substitution(self):
        telemetry.record_outcome("succeeded", {"stt_confidence": .8, "stt_ms": 100}, "first",
                                 audio_format="wav", language="en", sentiment="negative")
        telemetry.record_outcome("succeeded", {"stt_confidence": 1, "stt_ms": 200}, "second",
                                 sentiment="positive")
        telemetry.record_outcome("failed", {"stt_ms": 300}, "third")
        result = telemetry.session_summary()
        self.assertEqual(result["total_calls"], 3)
        self.assertEqual(result["totals"], {"requests": 3, "succeeded": 2, "failed": 1})
        self.assertEqual(result["avg_confidence"], .9)
        self.assertEqual(result["min_confidence"], .8)
        self.assertEqual(result["p95_stt_ms"], 300)
        self.assertEqual(result["sentiment_breakdown"], {"positive": 1, "neutral": 0, "negative": 1, "mixed": 0})
        self.assertEqual(result["calls"][0]["audio_format"], "wav")
        # A caller cannot mutate the process history by editing a returned snapshot.
        result["calls"][0]["metrics"]["stt_ms"] = -1
        self.assertEqual(telemetry.session_summary()["calls"][0]["metrics"]["stt_ms"], 100)

    def test_recent_call_window_and_nearest_rank_percentile(self):
        for index in range(1, 1002):
            telemetry.record_outcome("succeeded", {"stt_ms": index, "stt_confidence": .9}, str(index))
        result = telemetry.session_summary()
        self.assertEqual(result["total_calls"], 1001)
        self.assertEqual(len(telemetry._calls), 1000)
        self.assertEqual(len(result["calls"]), 10)
        self.assertEqual(result["calls"][0]["trace_id"], "992")
        self.assertEqual(result["p95_stt_ms"], 951)


class RecapTests(unittest.TestCase):
    def test_recap_counts_entity_categories_without_speaking_entity_names(self):
        analysis = {"key_terms": ["sampling"], "sentiment": {"label": "neutral"},
                    "entities": [{"text": "private-name", "category": "Person"},
                                 {"text": "another-name", "category": "Person"},
                                 {"text": "private-place", "category": "Location"}]}
        text = recap_text(analysis, {"notes": ["A population is divided into strata."]})
        self.assertIn("1 Location, 2 Person", text)
        self.assertNotIn("private-name", text)
        self.assertIn("1 key phrases", text)

    def test_recap_honestly_reports_no_entities(self):
        text = recap_text({"key_terms": [], "entities": [], "sentiment": {"label": "neutral"}}, {"notes": []})
        self.assertIn("Named entity types: none detected", text)
