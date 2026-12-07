# Final monitoring evidence — Lecture Notes Assistant

These are implementation and evidence-capture instructions, not a claim that the portal evidence has already been collected. Version 0.3.1 adds the assignment's Part G metric names while preserving the existing response and interface. The App Service plan was changed to B1 on December 7 for grading. Its startup command remains `bash startup.sh`; ffmpeg comes from `imageio-ffmpeg`, without installation in the startup script. Return to F1 or delete the paid plan after grading when no longer needed.

## Install, test, and publish

Copy the update files into the existing repository without copying a `.git`, `.env`, or virtual environment. Activate its virtual environment and run:

```bash
APPLICATIONINSIGHTS_CONNECTION_STRING="" python -m unittest discover -s tests -v
```

The prepared update passed 48 offline tests with mocked Azure services and in-memory telemetry. A real Azure test and portal ingestion are still required after deployment. Push the reviewed changes to main using the existing GitHub Actions workflow; wait for both jobs to pass. Do not enable the intentional failed-gate demonstration for this deployment.

Open `/health` on the live HTTPS site. Expect version `0.3.1`, all five setting-presence flags true, ffmpeg available, and Azure export enabled. Run one recording; confirm original audio, the source controls, and the spoken recap. The recap now includes counts by entity type.

Run the five recordings from the approved brief, saving each JSON response with the interface's download control. Record which filename corresponds to each trace ID in your private evaluation notes. The telemetry deliberately does not log filenames or recording content. Confirm `/telemetry-summary` reports actual calls, confidence statistics, and recent-call trace IDs. It resets on restart; Azure Monitor holds the exported evidence.

## Charts

Use Application Insights **lecture-notes-insights**, not the App Service platform metrics:

1. Under Monitoring → Metrics, choose the custom metric namespace containing the new names. Select `stt_confidence`, Average, with a time range covering the final tests.
2. Create a second chart containing `stage_stt_ms`, `stage_language_ms`, and `stage_tts_ms`, all Average. Capture it and pin it to an Azure dashboard. The Language stage includes the study-guide summary operation.
3. Allow several minutes for ingestion; new metric names may take 10–15 minutes to appear. If needed, inspect the names in Logs before selecting the namespace in Metrics.

## KQL: averages, minima, maxima, sample counts

Paste each query separately into Application Insights → Logs in KQL mode. These use Application Insights table names; a workspace-level query uses different tables/column casing. Histogram rows summarize multiple measurements, so compute weighted averages from sums and counts rather than averaging row averages.

```kusto
customMetrics
| where timestamp > ago(24h)
| where name in ("stt_confidence", "stt_duration_seconds", "stt_word_count",
                 "language_entity_count", "language_keyphrase_count", "language_sentiment",
                 "tts_char_count", "stage_stt_ms", "stage_language_ms", "stage_tts_ms",
                 "key_terms_per_minute")
| extend samples = iff(isnull(valueCount) or valueCount <= 0, 1.0, todouble(valueCount)),
         sample_sum = coalesce(valueSum, value),
         sample_min = coalesce(valueMin, value), sample_max = coalesce(valueMax, value)
| summarize average = sum(sample_sum) / sum(samples),
            minimum = min(sample_min), maximum = max(sample_max), call_count = sum(samples) by name
| order by name asc
```

For histograms, `call_count` is the count of recorded observations for that metric. Stage counts include measured failures; confidence skips unknown values. `language_sentiment` is a signed gauge, so its count is exported gauge samples, not pipeline calls. Use request events below or the session breakdown for exact sentiment call counts.

## KQL: confidence by call and format

The updated SERVER request includes success metadata, allowing one row per successful pipeline even when histogram metrics are aggregated:

```kusto
requests
| where timestamp > ago(24h)
| where tostring(customDimensions["event.name"]) == "pipeline_completed"
| project timestamp, operation_Id,
          confidence = todouble(customDimensions["stt.confidence"]),
          audio_format = tostring(customDimensions["audio.format"]),
          sentiment = tostring(customDimensions["sentiment"])
| order by timestamp asc
```

For sentiment counts, replace the final `order by` with `summarize call_count = count() by sentiment`. Missing confidence remains blank.

## KQL: locate a complete pipeline

```kusto
union requests, dependencies
| where timestamp > ago(24h)
| where operation_Id == "REPLACE_WITH_TRACE_ID_FROM_RESULT"
| project timestamp, name, duration, success, operation_Id, id, operation_ParentId
| order by timestamp asc
```

Open that request in the end-to-end transaction view. Capture the three stage spans and the `feature.study_guide_summary` span inside Language. Keep the earlier Track 1/Track 2 screenshots as supporting evidence; they do not replace the final metric charts or alert evidence.

## Low-confidence alert

1. In Application Insights → Alerts → Create alert rule, use the Application Insights resource as scope.
2. Select the custom `stt_confidence` metric. Set Average, Less than, threshold **0.80**, five-minute aggregation window, evaluation every five minutes. Use all dimension values rather than filtering out a recording format. Name it **low-stt-confidence**, severity **2**, Enabled. An email action group is optional in the assignment.
3. To demonstrate firing, temporarily set the threshold to **0.99** and process a real recording whose measured confidence is below 0.99. Do not manufacture a confidence value. Wait for ingestion and an evaluation cycle, then capture the fired alert.
4. Restore **0.80** and capture the enabled rule and final condition. The screenshot of the fired instance can explain that it used the temporary test threshold.

Do not leave the test threshold at 0.99 for submission. Metric availability, alert creation, and firing must be checked in the real portal; offline tests cannot prove them.
