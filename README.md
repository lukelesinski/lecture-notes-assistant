# Lecture Notes Assistant

**Track 1 update (v0.3.0):** Azure-selected summary notes, source-linked study items, improved source-based recall questions, and feature telemetry. See `CHECKPOINT3_TRACK1.md` for installation, testing, deployment, and evidence capture.

**Checkpoint 3:** both extensions are live. See [the checkpoint status and evidence](CHECKPOINT3.md), [Track 1 design draft](docs/FEATURE_TRACK1_DRAFT.md), [Track 2 design draft](docs/FEATURE_TRACK2_DRAFT.md), and [repository credential review](docs/SECURITY_REVIEW.md).

Python 3.12 / FastAPI prototype for short English lecture recordings. Checkpoint 2 adds a browser interface, a real Azure neural spoken recap, and correlated pipeline telemetry to the existing continuous-transcription and Azure Language backend.

## Run locally

Keep your existing `.env` in the project folder. It is not included in this update.

```bash
cd /Users/lukelesinski/lecture-notes-assistant
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
env -u AZURE_SPEECH_KEY -u AZURE_SPEECH_REGION python -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000/ (the app), http://127.0.0.1:8000/health, or http://127.0.0.1:8000/docs.
The `env -u` flags let the existing local `.env` supply Speech settings instead of stale shell values. In a fresh folder, create a Python 3.12 virtual environment first: `python3 -m venv .venv`.

Required server settings are listed in `.env.example`:

- `AZURE_SPEECH_KEY`
- `AZURE_SPEECH_REGION`
- `AZURE_LANGUAGE_KEY`
- `AZURE_LANGUAGE_ENDPOINT`
- `APPLICATIONINSIGHTS_CONNECTION_STRING` (needed for exported traces and metrics)

Use values from your existing Azure resources. Do not paste credentials or the connection string into chat, GitHub, or screenshots. App Service gets these settings through its environment variables; no `.env` is deployed. Missing Speech/Language configuration blocks processing; missing telemetry configuration permits local processing but does not produce Azure evidence.

## Main flow

1. Record in the browser or select an audio file, then submit it.
2. `POST /lecture-notes` continuously transcribes every utterance with Azure Speech.
3. Azure Language detects transcript language and extracts key phrases, entities, and sentiment.
4. Azure extractive summarization selects up to three notes. The app builds source-backed concepts and recall questions, with recording links and transcript highlighting.
5. Azure Speech synthesizes a bounded recap as MP3 using `en-US-JennyNeural`.
6. The page displays the guide, transcript timestamp buttons, and original/recap audio players.

The UI reports that processing is underway. It does not simulate individual stage completion. Actual per-stage durations and traces come from the server.

Supported uploads: WAV, MP3, M4A, AAC, WebM, OGG; maximum 25 MB and 90 seconds. The short-recording limit keeps this synchronous checkpoint demo manageable. It is not a full-lecture background-job implementation. Audio is normalized to 16 kHz, 16-bit mono PCM WAV. The `imageio-ffmpeg` wheel supplies a conversion binary if system ffmpeg is unavailable, including on Linux App Service. Use a normal pip wheel installation on supported platforms.

## Endpoints

| Method and route | Result |
| --- | --- |
| `GET /` | Browser interface |
| `GET /health` | App version, setting-presence flags, ffmpeg availability; no service connectivity test |
| `POST /transcribe` | Multipart `audio`; continuous transcript, confidence, words, timestamped segments, detected transcript language |
| `POST /analyze` | JSON `{ "text": "..." }`; Azure Language results |
| `POST /lecture-notes` | Multipart `audio`; full three-stage result, guide, base64 MP3, metrics, trace ID |
| `GET /telemetry-summary` | Content-free aggregate metrics for the current Python process |

The standalone `/transcribe` and `/analyze` utilities are retained. Use the combined `/lecture-notes` endpoint to demonstrate the three-stage trace.

```bash
curl --fail-with-body http://127.0.0.1:8000/lecture-notes -F 'audio=@/absolute/path/lecture-test-1.m4a' -o checkpoint2-response.json
```

The previous `checkpoint-response.json` remains historical Checkpoint 1 evidence. It does not show this update's TTS or telemetry. Capture a new real response after installing this version.

## Observability

Telemetry initializes after `.env` loading and before FastAPI/Azure service imports. One explicit ASGI request span contains three sequential child spans:

- `stage.speech_to_text`
- `stage.language_analysis`
- `stage.text_to_speech`

The main response includes `trace_id`, matching Application Insights `operation_Id`. Errors stop later stages and mark the failed stage. OpenTelemetry histograms export `stt_ms`, `language_ms`, `tts_ms`, `total_ms`, `stt_confidence`, audio duration, word/key-phrase/entity counts, positive sentiment confidence, TTS character count, and the domain metric **`key_terms_per_minute`**. A `lecture_pipeline_completed` custom event records success/failure without lecture content.

`key_terms_per_minute = distinct case-insensitive Azure key phrases / (audio duration seconds / 60)`

`/telemetry-summary` is process-local and resets on restart. Its `azure_export_enabled` flag indicates configuration, not verified ingestion. Azure portal traces/metrics from a real request are the required evidence. Telemetry export is batched; allow several minutes and keep the app running. See `CHECKPOINT2.md` for KQL and screenshot steps.

## Privacy and limitations

Temporary uploaded and converted server audio is deleted on success and failure. No lecture history or transcript database is created. Original recording and result audio stay in browser memory until the page closes/reloads; users can explicitly download result JSON. Azure services process content too; temporary-file deletion is not a claim about Azure service retention. Language requests set `disable_service_logs=True`.

Telemetry records numeric counts, timings, outcomes, and trace identifiers, not transcripts, term/entity text, audio, filenames, or credentials. The initial English recognition locale is `en-US`; detecting the language of its transcript does not provide multilingual audio recognition. Missing confidence remains `null`.

Notes are selected source sentences; contextual glossary entries quote the lecture rather than invent definitions. Questions are source-based recall templates. Fewer than three matching source sentences produces an explicit insufficient-material status. The Track 1 update adds Azure extractive summarization and per-item source links. Definition, process, and explanation question templates use explicit transcript evidence. Inputs under 25 words report insufficient material. See the draft feature record for limitations and live evidence.

One Python worker preserves the in-process Speech lock. It is not a distributed concurrency limit. Public access has no user accounts or rate-limiting in this checkpoint prototype; production access controls and longer asynchronous jobs are future work.

## Verification and deployment

```bash
APPLICATIONINSIGHTS_CONNECTION_STRING="" python -m unittest discover -s tests -v
python scripts/package.py
```

The packaging script writes `deployment.zip` with `main.py` at the ZIP root and excludes `.env`, virtual environments, and historical recording results. The updated GitHub workflow runs offline tests and packages source on main pushes and pull requests. With the OIDC setup in `CHECKPOINT3_TRACK2.md`, main pushes deploy the tested artifact and verify live health and the published commit. A normal push deployed successfully on November 30, and the deliberately selected failure demonstration skipped deployment. See `CHECKPOINT3.md` for the actual runs. The deployment job has `needs: test`; no Azure deployment occurs when tests fail.

See `CHECKPOINT2.md` for the original App Service setup. Live recordings and source controls were confirmed after automatic deployment on November 30. Repeat a live recording check after material changes: offline tests use mocked Azure responses and in-memory OpenTelemetry exporters.

## References

- Speech recognition: https://learn.microsoft.com/azure/ai-services/speech-service/how-to-recognize-speech?pivots=programming-language-python
- Speech synthesis: https://learn.microsoft.com/azure/ai-services/speech-service/how-to-speech-synthesis?pivots=programming-language-python
- Language SDK: https://learn.microsoft.com/python/api/overview/azure/ai-textanalytics-readme
- Azure Monitor SDK: https://learn.microsoft.com/python/api/overview/azure/monitor-opentelemetry-readme
- Python App Service: https://learn.microsoft.com/azure/app-service/quickstart-python
- Source ZIP deployment: https://learn.microsoft.com/azure/app-service/deploy-zip
- Bundled ffmpeg binary: https://github.com/imageio/imageio-ffmpeg

AI assistance helped prepare the implementation. Read and understand it; describe your own tests and observations in the final reflection.
