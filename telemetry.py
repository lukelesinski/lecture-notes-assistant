"""Content-free pipeline traces, Azure Monitor metrics, and process-local totals."""

from contextlib import contextmanager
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


def record_metric(name, value, unit="1", attributes=None):
    if value is None or not isinstance(value, (float, int)) or not math.isfinite(value):
        return
    with _lock:
        instrument = _instruments.get(name)
        if instrument is None:
            instrument = meter.create_histogram(name, unit=unit)
            _instruments[name] = instrument
    instrument.record(value, attributes=attributes or {})


@contextmanager
def stage(name, duration_metric, timings):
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
            span.set_attribute("stage.outcome", outcome)
            record_metric(duration_metric, elapsed, "ms", {"outcome": outcome})


def record_outcome(outcome, values, trace_id):
    """No transcript, filenames, entity text, or audio is accepted here."""
    global _latest
    safe = {name: value for name, value in values.items()
            if isinstance(value, (float, int)) and math.isfinite(value)}
    with _lock:
        _totals["requests"] += 1
        _totals[outcome] += 1
        for name, value in safe.items():
            _sums[name] = _sums.get(name, 0) + value
            _counts[name] = _counts.get(name, 0) + 1
        _latest = {"outcome": outcome, "trace_id": trace_id, "metrics": safe}
    for name, value in safe.items():
        # Stage histograms are recorded by stage(), including when they fail.
        if name not in ("stt_ms", "language_ms", "tts_ms", "study_guide_summary_ms"):
            record_metric(name, value, "ms" if name.endswith("_ms") else "1", {"outcome": outcome})
    logger.info("Lecture pipeline finished", extra={
        "microsoft.custom_event.name": "lecture_pipeline_completed",
        "pipeline.outcome": outcome, "pipeline.trace_id": trace_id,
        **safe,
    })


def session_summary():
    with _lock:
        return {
            "scope": "Current Python process only; resets on restart. Azure Monitor is the durable evidence.",
            "started_at": _started, "azure_export_enabled": EXPORT_ENABLED,
            "domain_metric": "key_terms_per_minute",
            "domain_metric_definition": "distinct case-insensitive Azure key phrases / audio duration in minutes",
            "totals": dict(_totals),
            "averages": {name: round(value / _counts[name], 4) for name, value in _sums.items()},
            "latest_request": _latest,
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
