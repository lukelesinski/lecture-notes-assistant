"""Create a bounded spoken recap using Azure neural text-to-speech."""

import base64
from collections import Counter
import os

from errors import AppError

VOICE = "en-US-JennyNeural"


def recap_text(analysis: dict, study_guide: dict) -> str:
    topics = ", ".join(analysis["key_terms"][:5]) or "No key phrases were identified"
    label = analysis["sentiment"]["label"]
    notes = " ".join(study_guide["notes"][:3])
    categories = Counter(entity.get("category") or "Uncategorized" for entity in analysis["entities"])
    entity_summary = ", ".join(f"{count} {category}" for category, count in sorted(categories.items())) or "none detected"
    # The baseline uses source sentences, not an invented generative summary.
    return (f"Lecture recap. Azure Language found {len(analysis['key_terms'])} key phrases. "
            f"Main topics: {topics}. The transcript sentiment is {label}. "
            f"Named entity types: {entity_summary}. "
            f"Selected lecture notes: {notes}")[:3000]


def synthesize_summary(text: str) -> dict:
    import azure.cognitiveservices.speech as speechsdk

    try:
        config = speechsdk.SpeechConfig(subscription=os.environ["AZURE_SPEECH_KEY"],
                                        region=os.environ["AZURE_SPEECH_REGION"])
        config.speech_synthesis_voice_name = VOICE
        config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz32KBitRateMonoMp3)
        synthesizer = speechsdk.SpeechSynthesizer(speech_config=config, audio_config=None)
        result = synthesizer.speak_text_async(text).get()
        if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted or not result.audio_data:
            raise AppError(502, "Azure text-to-speech failed. Check the Speech resource, voice availability, and quota.")
        return {"text": text, "voice": VOICE, "mime_type": "audio/mpeg",
                "audio_base64": base64.b64encode(result.audio_data).decode("ascii"),
                "character_count": len(text)}
    except AppError:
        raise
    except (RuntimeError, ValueError, OSError):
        raise AppError(502, "Azure text-to-speech could not start. Check the Speech settings and SDK installation.") from None
