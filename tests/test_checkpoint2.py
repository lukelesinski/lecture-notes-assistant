"""Offline integration checks: trace correlation, metric export, and TTS contract."""

import base64
import io
import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import StatusCode

from errors import AppError
import main
import audio_pipeline
import speech_output
import telemetry


class ObservabilityTests(unittest.TestCase):
    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(sampler=ALWAYS_ON)
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.reader = InMemoryMetricReader()
        self.metrics = MeterProvider(metric_readers=[self.reader])
        self.patches = [
            patch.object(telemetry, "tracer", self.provider.get_tracer("offline-test")),
            patch.object(telemetry, "meter", self.metrics.get_meter("offline-test")),
            patch.object(telemetry, "_instruments", {}),
            patch.dict(os.environ, {name: "offline-test" for name in main.SETTINGS}),
        ]
        for item in self.patches:
            item.start()
        self.client = TestClient(main.app)
        self.transcription = {"transcript": "Private lecture content.", "duration_seconds": 30,
                              "segments": [], "words": [], "confidence": .91}
        self.analysis = {"language": {"code": "en"}, "key_terms": ["lecture content"], "entities": [],
                         "sentiment": {"label": "neutral", "confidence_scores": {"positive": .1}}}
        self.spoken = {"text": "recap", "voice": "en-US-JennyNeural", "mime_type": "audio/mpeg",
                       "audio_base64": "bXAz", "character_count": 5}

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.provider.shutdown()
        self.metrics.shutdown()

    def request(self):
        return self.client.post("/lecture-notes", files={"audio": ("private-name.wav", b"audio", "audio/wav")})

    def test_one_request_contains_three_sequential_child_spans_and_real_metric_record(self):
        with patch("main.transcribe_upload", return_value=self.transcription), \
             patch("main.analyze_text", return_value=self.analysis), \
             patch("main.synthesize_summary", return_value=self.spoken):
            response = self.request()
        self.assertEqual(response.status_code, 200)
        spans = self.exporter.get_finished_spans()
        root = next(span for span in spans if span.name == "POST /lecture-notes")
        stages = [span for span in spans if span.name.startswith("stage.")]
        self.assertEqual([span.name for span in stages], ["stage.speech_to_text", "stage.language_analysis", "stage.text_to_speech"])
        for span in stages:
            self.assertIsNotNone(span.parent)
            self.assertEqual(span.context.trace_id, root.context.trace_id)
            self.assertEqual(span.parent.trace_id, root.context.trace_id)
            self.assertGreaterEqual(span.start_time, root.start_time)
            self.assertLessEqual(span.end_time, root.end_time)
        self.assertEqual(response.json()["trace_id"], f"{root.context.trace_id:032x}")
        self.assertLessEqual(stages[0].end_time, stages[1].start_time)
        self.assertLessEqual(stages[1].end_time, stages[2].start_time)
        feature = next(span for span in spans if span.name == "feature.study_guide_summary")
        self.assertEqual(feature.parent.span_id, stages[1].context.span_id)
        self.assertEqual(feature.context.trace_id, root.context.trace_id)
        exported = self.reader.get_metrics_data()
        metrics = {metric.name: metric for resource in exported.resource_metrics
                   for scope in resource.scope_metrics for metric in scope.metrics}
        point = metrics["key_terms_per_minute"].data.data_points[0]
        self.assertEqual(point.sum, 2)
        self.assertEqual(point.count, 1)
        expected_metrics = {"stt_confidence", "stt_duration_seconds", "stt_word_count",
                            "language_entity_count", "language_keyphrase_count", "language_sentiment",
                            "tts_char_count", "stage_stt_ms", "stage_language_ms", "stage_tts_ms"}
        self.assertTrue(expected_metrics.issubset(metrics))
        for name in expected_metrics:
            point = metrics[name].data.data_points[0]
            self.assertEqual(point.attributes["audio_format"], "wav")
            self.assertEqual(point.attributes["language"], "en")
            if name != "language_sentiment":
                self.assertEqual(point.count, 1, f"{name} must not be recorded twice")
        self.assertEqual(root.attributes["event.name"], "pipeline_completed")
        self.assertEqual(root.attributes["audio.format"], "wav")
        self.assertEqual(root.attributes["sentiment"], "neutral")
        for span in spans:
            self.assertNotIn("Private lecture content", repr(span.attributes))
            self.assertNotIn("private-name", repr(span.attributes))

    def test_failed_language_stage_stops_tts_and_marks_trace_failed(self):
        with patch("main.transcribe_upload", return_value=self.transcription), \
             patch("main.analyze_text", side_effect=AppError(502, "Language unavailable")), \
             patch("main.synthesize_summary") as tts:
            response = self.request()
        self.assertEqual(response.status_code, 502)
        tts.assert_not_called()
        spans = self.exporter.get_finished_spans()
        failed = next(span for span in spans if span.name == "stage.language_analysis")
        self.assertEqual(failed.status.status_code, StatusCode.ERROR)
        self.assertFalse(any(span.name == "stage.text_to_speech" for span in spans))
        summary = self.client.get("/telemetry-summary").json()
        self.assertEqual(summary["latest_request"]["outcome"], "failed")
        self.assertNotIn("Private lecture content", str(summary))
        root = next(span for span in spans if span.name == "POST /lecture-notes")
        self.assertEqual(root.attributes["event.name"], "pipeline_error")
        self.assertEqual(root.attributes["error.stage"], "language_analysis")
        self.assertEqual(root.status.status_code, StatusCode.ERROR)

    def test_negative_sentiment_is_exported_as_a_signed_measurement(self):
        self.analysis["sentiment"]["label"] = "negative"
        with patch("main.transcribe_upload", return_value=self.transcription), \
             patch("main.analyze_text", return_value=self.analysis), \
             patch("main.synthesize_summary", return_value=self.spoken):
            response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["metrics"]["language_sentiment"], -1)
        exported = self.reader.get_metrics_data()
        metrics = {metric.name: metric for resource in exported.resource_metrics
                   for scope in resource.scope_metrics for metric in scope.metrics}
        self.assertEqual(metrics["language_sentiment"].data.data_points[0].value, -1)

    def test_missing_confidence_is_omitted_from_export_instead_of_invented(self):
        self.transcription["confidence"] = None
        with patch("main.transcribe_upload", return_value=self.transcription), \
             patch("main.analyze_text", return_value=self.analysis), \
             patch("main.synthesize_summary", return_value=self.spoken):
            response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["metrics"]["stt_confidence"])
        exported = self.reader.get_metrics_data()
        metrics = {metric.name for resource in exported.resource_metrics
                   for scope in resource.scope_metrics for metric in scope.metrics}
        self.assertNotIn("stt_confidence", metrics)

    def test_raw_service_error_and_filename_do_not_enter_failure_telemetry(self):
        sensitive = "private transcript and service-key-placeholder"
        with patch("main.transcribe_upload", return_value=self.transcription), \
             patch("main.analyze_text", side_effect=RuntimeError(sensitive)):
            with self.assertLogs("lecture_notes", level="INFO") as logs:
                response = self.request()
        self.assertEqual(response.status_code, 500)
        spans = self.exporter.get_finished_spans()
        captured = repr([(span.attributes, span.events) for span in spans]) + repr(logs.records[0].__dict__)
        self.assertNotIn(sensitive, captured)
        self.assertNotIn("private-name", captured)
        self.assertEqual(logs.records[0].__dict__["microsoft.custom_event.name"], "pipeline_error")


class SpokenOutputTests(unittest.TestCase):
    def test_mp3_bytes_returned_without_server_speaker_or_disk_output(self):
        import azure.cognitiveservices.speech as sdk
        completed = MagicMock(reason=sdk.ResultReason.SynthesizingAudioCompleted, audio_data=b"mp3-bytes")
        with patch.dict(os.environ, {"AZURE_SPEECH_KEY": "offline-test", "AZURE_SPEECH_REGION": "northcentralus"}), \
             patch.object(sdk, "SpeechConfig") as config, patch.object(sdk, "SpeechSynthesizer") as synthesizer:
            synthesizer.return_value.speak_text_async.return_value.get.return_value = completed
            result = speech_output.synthesize_summary("A lecture recap.")
        self.assertEqual(base64.b64decode(result["audio_base64"]), b"mp3-bytes")
        config.return_value.set_speech_synthesis_output_format.assert_called_once_with(
            sdk.SpeechSynthesisOutputFormat.Audio16Khz32KBitRateMonoMp3)
        self.assertIsNone(synthesizer.call_args.kwargs["audio_config"])

    def test_failed_synthesis_does_not_return_fake_audio(self):
        import azure.cognitiveservices.speech as sdk
        canceled = MagicMock(reason=sdk.ResultReason.Canceled, audio_data=b"")
        with patch.dict(os.environ, {"AZURE_SPEECH_KEY": "offline-test", "AZURE_SPEECH_REGION": "northcentralus"}), \
             patch.object(sdk, "SpeechConfig"), patch.object(sdk, "SpeechSynthesizer") as synthesizer:
            synthesizer.return_value.speak_text_async.return_value.get.return_value = canceled
            with self.assertRaises(AppError) as raised:
                speech_output.synthesize_summary("A lecture recap.")
        self.assertEqual(raised.exception.status_code, 502)

    def test_long_recording_is_rejected_before_azure_call(self):
        with patch("audio_pipeline.normalize_audio", side_effect=lambda source, target: source), \
             patch("audio_pipeline.wav_duration", return_value=91), \
             patch("audio_pipeline.recognize_file") as recognize:
            with self.assertRaises(AppError) as raised:
                audio_pipeline.transcribe_upload(io.BytesIO(b"test"), "lecture.wav")
        self.assertEqual(raised.exception.status_code, 422)
        recognize.assert_not_called()

    def test_browser_page_is_served_without_credentials(self):
        client = TestClient(main.app)
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertEqual(client.get("/static/app.js").status_code, 200)


if __name__ == "__main__":
    unittest.main()
