"""Azure extractive summaries with source character offsets, never local substitutes."""

import os
from concurrent.futures import TimeoutError

from errors import AppError


def summarize_transcript(text: str, language: str = "en") -> dict:
    from azure.ai.textanalytics import ExtractiveSummaryAction, TextAnalyticsClient
    from azure.core.credentials import AzureKeyCredential
    from azure.core.exceptions import AzureError

    # More text is needed for useful summarization; make the skipped case explicit.
    if len(text.split()) < 25:
        return {"status": "insufficient_material", "sentences": [],
                "provider": "Azure AI Language", "method": "extractive",
                "message": "Record at least 25 words of lecture content for a useful summary."}
    try:
        with TextAnalyticsClient(
            os.environ["AZURE_LANGUAGE_ENDPOINT"], AzureKeyCredential(os.environ["AZURE_LANGUAGE_KEY"]),
            retry_total=1, connection_timeout=10, read_timeout=30,
        ) as client:
            job = client.begin_analyze_actions(
                [text], language=language, polling_interval=2,
                actions=[ExtractiveSummaryAction(max_sentence_count=3, order_by="Offset",
                    string_index_type="UnicodeCodePoint", disable_service_logs=True)],
            )
            documents = job.result(timeout=70)
            if documents is None:
                raise AppError(504, "Study-guide summarization timed out. Please retry with a short recording.")
            sentences = []
            for document in documents:
                for result in document:
                    if result.is_error:
                        raise AppError(502, "Azure study-guide summarization returned an error. Check Language availability and quota.")
                    for sentence in result.sentences:
                        start, length = sentence.offset, sentence.length
                        if (not isinstance(start, int) or not isinstance(length, int)
                                or start < 0 or length <= 0 or start + length > len(text)
                                or text[start:start + length] != sentence.text):
                            raise AppError(502, "Azure summary offsets did not match the transcript. Source links were not generated.")
                        sentences.append({"text": sentence.text, "offset": start, "length": length,
                                          "rank_score": sentence.rank_score})
            if not sentences:
                raise AppError(502, "Azure returned no summary sentences for this recording.")
            return {"status": "ready", "provider": "Azure AI Language", "method": "extractive",
                    "sentences": sorted(sentences, key=lambda item: item["offset"]),
                    "message": "Three or fewer key sentences selected by Azure from the lecture."}
    except AppError:
        raise
    except TimeoutError:
        raise AppError(504, "Study-guide summarization timed out. Please retry with a short recording.") from None
    except AzureError as error:
        if getattr(error, "status_code", None) == 429:
            raise AppError(503, "Azure summarization is rate-limited. Wait briefly and try again.") from None
        raise AppError(502, "Azure study-guide summarization could not complete. Check Language settings and service availability.") from None
