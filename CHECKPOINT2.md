# Checkpoint 2 working checklist

Due Wednesday, November 25, 2026, 11:59 p.m. The code additions are prepared, but the live deployment and portal evidence are not established by this ZIP.

## 1. Install the update without replacing your credentials

Extract the ZIP. Copy the contents of `lecture-notes-assistant-checkpoint2` into your existing project folder, replacing matching code files. Keep your existing `.env`, `.venv`, and `.git`. The update contains no `.env` or live credentials.

If the extracted folder is directly inside Downloads, this Mac command copies the update without deleting existing files:

```bash
rsync -av --exclude='.env' --exclude='.venv' --exclude='.git' ~/Downloads/lecture-notes-assistant-checkpoint2/ /Users/lukelesinski/lecture-notes-assistant/
cd /Users/lukelesinski/lecture-notes-assistant
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
env -u AZURE_SPEECH_KEY -u AZURE_SPEECH_REGION python -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000/ and run your 51-second `lecture-test-1.m4a` recording. Confirm transcript, Language results, notes/questions, and a playable spoken recap. `/health` should show ffmpeg available. Verify all five configuration flags, including Application Insights, without showing their values.

## 2. Deploy the main flow on App Service

After the local test passes:

1. In Azure Portal create or reuse a **Linux App Service Web App**, **Code**, **Python 3.12**. Use **Free F1** explicitly. Start with an allowed region such as North Central US; availability/policy is determined by your subscription. Reuse existing Speech, Language, and Application Insights resources. Do not change to a paid plan as an automatic fallback.
2. In the Web App's Environment variables / App settings, enter the same five values from local `.env` manually. Keep them server-side. Also add `SCM_DO_BUILD_DURING_DEPLOYMENT=true`. For this low-volume evidence run, ensure sampling exports the request: `OTEL_TRACES_SAMPLER=microsoft.fixed_percentage` and `OTEL_TRACES_SAMPLER_ARG=1.0`.
3. Set Startup Command to **`bash startup.sh`**. Keep one worker. Enable HTTPS Only. Save settings and restart as needed. Do not enable a second Python auto-instrumentation agent on top of this SDK setup.
4. In the local project terminal run `python scripts/package.py`. Upload the resulting **deployment.zip** through the Azure Cloud Shell upload control. This deployment ZIP is distinct from the download ZIP containing the project folder.
5. In Cloud Shell **Bash**, deploy to the existing app. Substitute your actual resource group and web-app name; do not include credentials:

```bash
az webapp deploy --resource-group YOUR_RESOURCE_GROUP --name YOUR_WEB_APP --src-path deployment.zip --type zip
```

6. Wait for a successful build/deploy, then open the default HTTPS URL shown by App Service. Test `/health` and run the recording through the browser at that URL. If the default Azure landing page appears, verify the startup command, the ZIP root, and build automation setting. Check Log stream for dependency/startup failures.

App Service F1 has shared compute, daily CPU limits, and can idle. Use short recordings for the checkpoint; verify the URL near submission. Actual Azure credit balance must be read from your own subscription/education credit page.

## 3. Capture one correlated trace

Run one successful recording on the deployed URL. Copy its Application Insights operation ID from Processing details (also `trace_id` in result JSON).

In the matching Application Insights resource, open Transaction search / Search, select the `POST /lecture-notes` request, then End-to-end transaction details. Show the request plus all three custom spans and durations in one waterfall screenshot. Additional Azure dependency spans can also appear. Do not use three unrelated requests as evidence.

Use Logs if you need to locate the operation (replace the placeholder):

```kusto
union requests, dependencies
| where timestamp > ago(2h)
| where operation_Id == "PASTE_TRACE_ID_FROM_RESULT"
| project timestamp, name, duration, operation_Id, id, operation_ParentId, success
| order by timestamp asc
```

The three required child names are `stage.speech_to_text`, `stage.language_analysis`, and `stage.text_to_speech`.

## 4. Show the domain metric working

Name: **key_terms_per_minute**.
Definition: number of distinct case-insensitive Azure key phrases divided by recording duration in minutes.

In Application Insights Logs run:

```kusto
customMetrics
| where timestamp > ago(2h)
| where name == "key_terms_per_minute"
| extend sample_count = coalesce(valueCount, 1)
| extend sample_sum = coalesce(valueSum, value)
| project timestamp, name, sample_count, average_terms_per_minute = sample_sum / sample_count
| order by timestamp desc
```

Take a screenshot with at least one nonzero metric value from your actual recording. You can also use Metrics > custom metric namespace > `key_terms_per_minute` > Average. Compare the value with the returned JSON and `/telemetry-summary`. Local JSON alone is not Azure ingestion evidence. Wait several minutes if needed, check the time range/resource, and keep the app running.

For later Part G latency work:

```kusto
customMetrics
| where timestamp > ago(24h)
| where name in ("stt_ms", "language_ms", "tts_ms", "total_ms")
| extend n = coalesce(valueCount, 1), s = coalesce(valueSum, value)
| summarize average_ms = sum(s) / sum(n) by name
```

These queries use the Application Insights table names. If you open the Log Analytics workspace directly, its equivalents are AppRequests, AppDependencies, and AppMetrics with different column casing.

## 5. Complete the checkpoint status update

Update these descriptions after real testing. Do not submit the pending items as done.

| Area | Current evidence/status |
| --- | --- |
| A — resources/configuration | Existing resources used for Checkpoint 1; verify current settings and balance |
| B — transcription | Previously worked locally; rerun after this update |
| C — Language | Previously worked locally; rerun after this update |
| D — spoken output | Implemented; Azure playback verification pending |
| E — frontend | Implemented; local and deployed browser tests pending |
| F — HTTPS deployment | Pending creation/deploy and real main-flow test |
| G — observability | Instrumentation implemented and tested offline; portal ingestion/screenshots pending; final alert work remains |
| Track 1 — source-backed study guide | Baseline notes/glossary/quiz and transcript timestamp navigation; Azure extractive summarization and per-item source links remain |
| Track 2 — CI/CD | Test workflow supplied; push/run verification, gated deployment job, fail/pass evidence remain |
| Azure credit | Enter actual remaining dollar balance and date checked |

Checkpoint submission: live HTTPS URL, one request trace screenshot with three stages, domain metric name + working evidence, A–G/track status, actual Azure credit balance, and blockers/remaining plan.

Suggested remaining 12-day plan (November 26–December 7; revise to reflect your progress):

- November 26–29: deepen Track 1 with Azure extractive summarization, source links for study items, sparse-input handling, and tests across the five planned recordings.
- November 30–December 3: complete Track 2 test-gated deployment and fail/pass evidence; complete Part G dashboards/KQL and test the required confidence alert.
- December 4–7: test the live app, resolve failures, finish the two feature records, cloud comparison, final reflection/report, evidence, repository cleanup, and short demo.

Current unknowns/blockers: Azure deployment availability/policy, real TTS response, telemetry ingestion, and current credit balance. Record actual failures and resolutions rather than treating these possibilities as established problems.
