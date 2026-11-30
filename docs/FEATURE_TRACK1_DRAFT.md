# Feature Design Record — Source-backed study guide

**Draft, November 30, 2026. Live feature and Application Insights evidence captured.**

## What and why

Students need a focused review aid and a way to check its claims. The original prototype selected many transcript sentences and generated fill-in-the-blank questions. This extension uses Azure extractive summarization to select up to three key sentences, adds source passages and audio links to notes, concepts, and questions, and produces definition, process, and explanation questions when supported by the lecture. Source links help students identify transcription mistakes and review the original explanation.

## Azure services

The feature deepens Azure AI Language F0 with extractive summarization and Azure Speech F0 with word/utterance timestamps. It reuses App Service Linux F1 and Application Insights. A successful summarization compatibility call against the existing Language resource was confirmed on November 30. Microsoft lists summarization within the shared 5,000 free text records/month allowance; summarization counts input plus output text. Expected summarization cost is $0 while usage remains within the shared free allowance. No new resource or pricing-tier change is required. Monitoring charges depend on ingestion and account terms.

Pricing: https://azure.microsoft.com/en-us/pricing/details/language/

## Design

1. Speech returns the transcript, words, and timed utterances.
2. Language extracts key phrases, entities, and sentiment.
3. Azure extractive summarization selects sentences and returns character offsets.
4. The backend validates each offset against the transcript and maps evidence to aligned word timestamps or the containing utterance.
5. Source-based rules form questions and extract explicitly stated definitions; other concepts show contextual passages.
6. Every study item exposes its evidence, a playback starting point when available, and transcript highlighting. The selected notes also feed the existing spoken recap.
7. The `feature.study_guide_summary` span is nested inside the Language stage. Metrics record summary latency, note count, audio-link count, and question count.

## Build notes

AI assistance generated the summary client, evidence mapping, question rules, interface controls, and offline tests. Tests check exact source offsets, Unicode handling, timestamp fallback, distinct questions, failed service calls, and the nested feature span. The earlier trace test was corrected to allow FastAPI's intermediate endpoint span. Local and live source playback and transcript highlighting were confirmed on November 30. Testing revealed that playback needed a nearby pause control; a Pause audio button was added and checked before deployment.

## Evidence

Live URL: https://lecture-notes-assistant-ll-cvh2frdydwhdftg5.westus-01.azurewebsites.net/

The November 30 live screenshot shows notes about stratified sampling, timestamped source passages with Listen/Pause/Highlight controls, and a revealed practice question and answer. Application Insights shows `feature.study_guide_summary` nested inside the Language stage, alongside Speech-to-text and Text-to-speech. Operation ID: `b0eefbc91f9fd4cb92491a41aa522b98`; summary call status `true`, duration about 2.9 seconds. A separate Logs screenshot shows three successful summary calls. Attach the live-interface and selected-summary-span screenshots to the submission. Confirm the actual uploaded recording filename when personalizing this record.

## Limitations and next steps

Extractive notes retain the lecture's wording. Questions use rules and can be less natural than model-generated questions. Definitions appear only when explicitly stated. Short inputs are flagged; missing word alignment falls back to segment-level audio timing. The prototype accepts English recordings up to 90 seconds/25 MB. Next steps are evaluation across five recordings and more robust educational question generation. Azure summarization-job results may be retrievable for 24 hours; the app itself does not store lecture history.
