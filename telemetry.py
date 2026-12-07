"""Content-free pipeline traces, Azure Monitor metrics, and process-local totals."""

from contextlib import contextmanager
from contextvars import ContextVar
from collections import Counter, deque
from copy import deepcopy
from datetime import datetime, timezone
import logging
import math
import os
import threading
from time import perf_counter

from opentelemetry import metrics, trace
from opentelemetry.propagate import extract
from opentelemetry.trace import SpanKind, Status, StatusCode

EXPORT_ENABLED = False
_initialized = False
logger = logging.getLogger("lecture_notes")
logger.setLevel(logging.INFO)


def initialize_telemetry():
    """Call after loading .env and before importing FastAPI or Azure service SDKs."""
    global EXPORT_ENABLED, _initialized
    if _initialized:
        return
    connection = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "").strip()
    if connection and not connection.startswith(("your-", "replace_with_")):
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry.sdk.resources import Resource

        configure_azure_monitor(
            connection_string=connection,
            resource=Resource.create({"service.name": "lecture-notes-assistant"}),
            logger_name="lecture_notes",
            sampling_ratio=1.0,
            # A single explicit ASGI server span below avoids duplicate framework spans.
            instrumentation_options={"fastapi": {"enabled": False}},
            disable_offline_storage=True,
            enable_live_metrics=False,
        )
        EXPORT_ENABLED = True
    _initialized = True


tracer = trace.get_tracer("lecture_notes.pipeline")
meter = metrics.get_meter("lecture_notes.pipeline")
_instruments = {}
_lock = threading.Lock()
_started = datetime.now(timezone.utc).isoformat()
_totals = {"requests": 0, "succeeded": 0, "failed": 0}
_sums = {}
_counts = {}
_latest = None
_minimums = {}
_sentiments = Counter()
_calls = deque(maxlen=1000)
_request_span = ContextVar("lecture_request_span", default=None)
METRIC_ALIASES = {
    "audio_duration_seconds": "stt_duration_seconds",
    "word_count": "stt_word_count",
    "entity_count": "language_entity_count",
    "key_phrase_count": "language_keyphrase_count",
    "tts_character_count": "tts_char_count",
    "stt_ms": "stage_stt_ms", "language_ms": "stage_language_ms", "tts_ms": "stage_tts_ms",
}
STAGE_METRICS = {"stt_ms", "language_ms", "tts_ms", "study_guide_summary_ms",
                 "stage_stt_ms", "stage_language_ms", "stage_tts_ms"}


def pipeline_span():
    """Use our SERVER span even if SDK instrumentation adds an inner endpoint span."""
    return _request_span.get() or trace.get_current_span()


def with_metric_aliases(values):
    return {**values, **{alias: values[name] for name, alias in METRIC_ALIASES.items() if name in values}}


def record_metric(name, value, unit="1", attributes=None):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        return
    with _lock:
        instrument = _instruments.get(name)
        if instrument is None:
            # A histogram cannot record negative values. Sentiment uses a signed gauge.
            instrument = (meter.create_gauge(name, unit=unit) if name == "language_sentiment"
                          else meter.create_histogram(name, unit=unit))
            _instruments[name] = instrument
    if name == "language_sentiment":
        instrument.set(value, attributes=attributes or {})
    else:
        instrument.record(value, attributes=attributes or {})


@contextmanager
def stage(name, duration_metric, timings, attributes=None):
    started = perf_counter()
    outcome = "failed"
    with tracer.start_as_current_span(name, record_exception=False, set_status_on_exception=False) as span:
        try:
            yield span
            outcome = "succeeded"
            span.set_status(Status(StatusCode.OK))
        except Exception:
            span.set_status(Status(StatusCode.ERROR, "Pipeline stage failed"))
            raise
        finally:
            elapsed = round((perf_counter() - started) * 1000, 1)
            timings[duration_metric] = elapsed
            span.set_attribute("stage.duration_ms", elapsed)
            span.set_attribute("duration_ms", elapsed)
            span.set_attribute("stage.outcome", outcome)
            record_metric(duration_metric, elapsed, "ms", {"outcome": outcome})
            if duration_metric in METRIC_ALIASES:
                alias = METRIC_ALIASES[duration_metric]
                timings[alias] = elapsed
                record_metric(alias, elapsed, "ms", {**(attributes or {}), "outcome": outcome})


def record_outcome(outcome, values, trace_id, *, audio_format="unknown", language="unknown", sentiment=None):
    """No transcript, filenames, entity text, or audio is accepted here."""
    global _latest
    safe = {name: value for name, value in with_metric_aliases(values).items()
            if not isinstance(value, bool) and isinstance(value, (float, int)) and math.isfinite(value)}
    audio_format = audio_format if audio_format in {"wav", "mp3", "m4a", "aac", "webm", "ogg"} else "unknown"
    language = language if language in {"en", "en-US"} else "unknown"
    sentiment = sentiment if sentiment in {"positive", "neutral", "negative", "mixed"} else None
    attributes = {"outcome": outcome, "audio_format": audio_format, "language": language}
    with _lock:
        _totals["requests"] += 1
        _totals[outcome] += 1
        for name, value in safe.items():
            _sums[name] = _sums.get(name, 0) + value
            _counts[name] = _counts.get(name, 0) + 1
            _minimums[name] = min(_minimums.get(name, value), value)
        if outcome == "succeeded" and sentiment:
            _sentiments[sentiment] += 1
        _latest = {"outcome": outcome, "trace_id": trace_id, "metrics": safe}
        _calls.append({"timestamp": datetime.now(timezone.utc).isoformat(),
                       **deepcopy(_latest), "audio_format": audio_format,
                       "language": language, "sentiment": sentiment})
    for name, value in safe.items():
        # Stage histograms are recorded by stage(), including when they fail.
        if name not in STAGE_METRICS:
            unit = "ms" if name.endswith("_ms") else "s" if name.endswith("_seconds") else "1"
            record_metric(name, value, unit, attributes)
    logger.info("Lecture pipeline finished", extra={
        "microsoft.custom_event.name": "pipeline_completed" if outcome == "succeeded" else "pipeline_error",
        "pipeline.outcome": outcome, "pipeline.trace_id": trace_id,
        **safe,
    })


def session_summary():
    with _lock:
        averages = {name: round(value / _counts[name], 4) for name, value in _sums.items()}
        stt_times = sorted(call["metrics"]["stt_ms"] for call in _calls if "stt_ms" in call["metrics"])
        return {
            "scope": "Current Python process only; resets on restart. Azure Monitor is the durable evidence.",
            "started_at": _started, "azure_export_enabled": EXPORT_ENABLED,
            "domain_metric": "key_terms_per_minute",
            "domain_metric_definition": "distinct case-insensitive Azure key phrases / audio duration in minutes",
            "totals": dict(_totals),
            "averages": averages,
            "total_calls": _totals["requests"],
            "avg_confidence": averages.get("stt_confidence"),
            "min_confidence": _minimums.get("stt_confidence"),
            "p95_stt_ms": stt_times[math.ceil(.95 * len(stt_times)) - 1] if stt_times else None,
            "p95_definition": "Nearest-rank percentile of measured STT stage durations (successful or failed) in the last 1000 calls.",
            "sentiment_breakdown": {label: _sentiments[label] for label in ("positive", "neutral", "negative", "mixed")},
            "calls": deepcopy(list(_calls)[-10:]),
            "latest_request": deepcopy(_latest),
        }


class RequestTraceMiddleware:
    """One SERVER request span; all three stages inherit its trace and parent ID."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] not in ("/lecture-notes", "/transcribe", "/analyze"):
            return await self.app(scope, receive, send)
        headers = {key.decode("latin1"): value.decode("latin1") for key, value in scope.get("headers", [])}
        with tracer.start_as_current_span(
            f"{scope['method']} {scope['path']}", kind=SpanKind.SERVER,
            context=extract(headers), record_exception=False, set_status_on_exception=False,
            attributes={"http.request.method": scope["method"], "http.route": scope["path"]},
        ) as span:
            token = _request_span.set(span)
            async def traced_send(message):
                if message["type"] == "http.response.start":
                    status = message["status"]
                    span.set_attribute("http.response.status_code", status)
                    if status >= 500:
                        span.set_status(Status(StatusCode.ERROR, "HTTP request failed"))
                await send(message)
            try:
                await self.app(scope, receive, traced_send)
            except Exception:
                span.set_status(Status(StatusCode.ERROR, "Unhandled request failure"))
                raise
            finally:
                _request_span.reset(token)
