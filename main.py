"""Lecture Notes Assistant: three-stage pipeline and browser interface."""

import os
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

from telemetry import initialize_telemetry

initialize_telemetry()

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, Field, field_validator

from audio_pipeline import ffmpeg_executable, transcribe_upload
from errors import AppError
from language_service import analyze_text, detect_transcript_language
from source_study_guide import make_source_study_guide
from summary_service import summarize_transcript
from speech_output import recap_text, synthesize_summary
from telemetry import RequestTraceMiddleware, pipeline_span, record_outcome, session_summary, stage, with_metric_aliases

app = FastAPI(title="Lecture Notes Assistant", version="0.3.1",
              description="Upload an English lecture segment for continuous transcription and Azure Language analysis.")
app.add_middleware(RequestTraceMiddleware)
app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

SETTINGS = ["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "AZURE_LANGUAGE_KEY",
            "AZURE_LANGUAGE_ENDPOINT", "APPLICATIONINSIGHTS_CONNECTION_STRING"]


def require_settings(names):
    missing = [name for name in names if not os.getenv(name, "").strip()
               or os.getenv(name, "").startswith(("replace_with_", "your-"))]
    if missing:
        raise AppError(503, "Configure these server settings (local .env or App Service environment variables): " + ", ".join(missing))


@app.exception_handler(AppError)
async def application_error(request, error):
    headers = {"Retry-After": "10"} if error.status_code in (429, 503) else None
    return JSONResponse(status_code=error.status_code, content={"error": error.message}, headers=headers)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("static") / "index.html")


@app.get("/health")
def health():
    # Reports presence only: never returns credential values. This is not an Azure connectivity test.
    configured = {name: bool(os.getenv(name, "").strip()) for name in SETTINGS}
    return {"status": "ok", "version": app.version, "configuration_present": configured,
            "azure_export_enabled": session_summary()["azure_export_enabled"],
            "ffmpeg_available": ffmpeg_executable() is not None}


@app.get("/telemetry-summary")
def telemetry_summary():
    return session_summary()


class TextInput(BaseModel):
    text: str = Field(min_length=1, max_length=40_000)

    @field_validator("text")
    @classmethod
    def meaningful_text(cls, value):
        if not value.strip():
            raise ValueError("Provide nonempty lecture text.")
        return value.strip()


@app.post("/analyze")
def analyze(body: TextInput):
    require_settings(["AZURE_LANGUAGE_KEY", "AZURE_LANGUAGE_ENDPOINT"])
    return analyze_text(body.text)


@app.post("/transcribe")
def transcribe(audio: UploadFile = File(...)):
    require_settings(SETTINGS[:4])
    result = transcribe_upload(audio.file, audio.filename)
    result["language"] = detect_transcript_language(result["transcript"])
    return result


@app.post("/lecture-notes")
def lecture_notes(audio: UploadFile = File(...)):
    start = perf_counter()
    timings = {}
    span = pipeline_span()
    context = span.get_span_context()
    trace_id = f"{context.trace_id:032x}" if context.is_valid else None
    # Keep telemetry dimensions low-cardinality; never export the supplied filename.
    suffix = Path(audio.filename or "").suffix.lower().lstrip(".")
    audio_format = suffix if suffix in {"wav", "mp3", "m4a", "aac", "webm", "ogg"} else "unknown"
    attributes = {"audio_format": audio_format, "language": "en"}
    span.set_attribute("audio.format", audio_format)
    current_stage = "configuration"
    try:
        require_settings(SETTINGS[:4])
        current_stage = "speech_to_text"
        with stage("stage.speech_to_text", "stt_ms", timings, attributes) as stt_span:
            transcription = transcribe_upload(audio.file, audio.filename)
            if transcription["confidence"] is not None:
                stt_span.set_attribute("stt.confidence", transcription["confidence"])
            stt_span.set_attribute("stt.word_count", len(transcription["transcript"].split()))
        current_stage = "transcript_validation"
        if len(transcription["transcript"]) > 40_000:
            raise AppError(422, "For this prototype, use a lecture segment with at most 40,000 transcript characters.")
        current_stage = "language_analysis"
        with stage("stage.language_analysis", "language_ms", timings, attributes) as language_span:
            analysis = analyze_text(transcription["transcript"])
            transcription["language"] = analysis["language"]
            attributes["language"] = "en" if analysis["language"]["code"] == "en" else "unknown"
            language_span.set_attribute("entity_count", len(analysis["entities"]))
            language_span.set_attribute("sentiment", analysis["sentiment"]["label"])
            current_stage = "study_guide_summary"
            with stage("feature.study_guide_summary", "study_guide_summary_ms", timings) as summary_span:
                summary = summarize_transcript(transcription["transcript"], analysis["language"]["code"])
                study_guide = make_source_study_guide(transcription["transcript"], analysis["key_terms"],
                                                     summary, transcription.get("segments", []))
                summary_span.set_attribute("feature.summary_status", summary["status"])
                summary_span.set_attribute("feature.source_link_count", study_guide["source_link_count"])
        current_stage = "text_to_speech"
        with stage("stage.text_to_speech", "tts_ms", timings, attributes) as tts_span:
            spoken_summary = synthesize_summary(recap_text(analysis, study_guide))
            tts_span.set_attribute("char_count", spoken_summary["character_count"])
        duration = transcription["duration_seconds"]
        values = with_metric_aliases({
            **timings, "total_ms": round((perf_counter() - start) * 1000, 1),
            "key_terms_per_minute": round(len(analysis["key_terms"]) * 60 / duration, 2) if duration else None,
            "stt_confidence": transcription["confidence"], "audio_duration_seconds": duration,
            "word_count": len(transcription["transcript"].split()),
            "key_phrase_count": len(analysis["key_terms"]), "entity_count": len(analysis["entities"]),
            "sentiment_positive": analysis["sentiment"].get("confidence_scores", {}).get("positive"),
            # Match the assignment's label mapping; mixed maps to 0 and is separately labelled.
            "language_sentiment": {"positive": 1.0, "neutral": 0.0, "negative": -1.0}.get(analysis["sentiment"]["label"], 0.0),
            "tts_character_count": spoken_summary["character_count"],
            "study_guide_note_count": len(study_guide["note_items"]),
            "study_guide_source_link_count": study_guide["source_link_count"],
            "study_guide_question_count": len(study_guide["quiz"]),
        })
        for name, value in values.items():
            if value is not None:
                span.set_attribute("pipeline." + name, value)
        span.set_attribute("pipeline.outcome", "succeeded")
        span.set_attribute("event.name", "pipeline_completed")
        if transcription["confidence"] is not None:
            span.set_attribute("stt.confidence", transcription["confidence"])
        span.set_attribute("stt.language", attributes["language"])
        span.set_attribute("entities.count", len(analysis["entities"]))
        span.set_attribute("sentiment", analysis["sentiment"]["label"])
        record_outcome("succeeded", values, trace_id, **attributes, sentiment=analysis["sentiment"]["label"])
        return {"product": "Lecture Notes Assistant", "transcription": transcription,
                "analysis": analysis, "study_guide": study_guide, "spoken_summary": spoken_summary,
                "metrics": values, "trace_id": trace_id}
    except Exception as error:
        span.set_attribute("pipeline.outcome", "failed")
        safe_message = f"Lecture pipeline failed during {current_stage}."
        span.set_attribute("event.name", "pipeline_error")
        span.set_attribute("error.stage", current_stage)
        span.set_attribute("error.message", safe_message)
        span.set_status(Status(StatusCode.ERROR, safe_message))
        span.record_exception(RuntimeError(safe_message))
        record_outcome("failed", {**timings, "total_ms": round((perf_counter() - start) * 1000, 1)}, trace_id, **attributes)
        if isinstance(error, AppError):
            raise
        raise AppError(500, "Lecture processing failed. Check the matching request trace for the failed stage.") from None
