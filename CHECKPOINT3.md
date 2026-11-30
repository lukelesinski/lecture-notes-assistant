# Checkpoint 3 — Lecture Notes Assistant

Luke Lesinski · November 30, 2026

Live URL: https://lecture-notes-assistant-ll-cvh2frdydwhdftg5.westus-01.azurewebsites.net/

Repository: https://github.com/lukelesinski/lecture-notes-assistant

## Track 1: source-backed study guide — working live

Azure AI Language extractive summarization selects up to three lecture sentences. Notes, contextual concepts, and source-based practice questions link to their supporting transcript passages. Students can play the original recording from a timestamp, pause nearby, or highlight the evidence in the transcript. Notes preserve the lecture's wording; questions use rules rather than a generative model.

The live stratified-sampling example shows summary notes, timestamped source controls, and a revealed question and answer. Playback and highlighting were checked locally and live. Application Insights shows `feature.study_guide_summary` nested inside `stage.language_analysis`, with a successful call lasting about 2.9 seconds. The operation ID is `b0eefbc91f9fd4cb92491a41aa522b98`.

Evidence: [live feature](docs/evidence/track1-live.png) · [feature trace](docs/evidence/track1-trace.png)

Draft Feature Design Record: [source-backed study guide](docs/FEATURE_TRACK1_DRAFT.md)

## Track 2: test-gated automatic deployment — working

GitHub Actions runs the offline tests, packages the tested source, and deploys that artifact to Azure App Service after tests pass. The deployment uses OIDC with a managed identity scoped to this web app. A smoke check verifies live readiness and the exact published commit. Forty offline tests passed. One recording also processed successfully after automated deployment.

- [Successful deployment](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46520282685): both jobs passed after correcting an OIDC subject mismatch.
- [Intentional failure demonstration](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46522222887): the selected demo test failed and deployment was skipped; the working live app was unaffected.
- [Normal push after saving the fix](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46522796766): both jobs passed for commit `85cfcfd`.

Evidence: [successful workflow](docs/evidence/track2-success.png) · [blocked deployment](docs/evidence/track2-blocked.png)

Additional draft Feature Design Record: [automated tests and deployment](docs/FEATURE_TRACK2_DRAFT.md)

## Required status update

- **Demo video:** not started. It is planned before the December 7 final submission; a completed video is not required for this checkpoint.
- **Part H:** not started. It is an optional extension for CSC 345 and is not claimed as implemented here.
- **Repository credentials:** no keys detected by automated scans of the current files and all four fetched commits. `.env` and deployment ZIPs are not tracked. See the [dated credential review](docs/SECURITY_REVIEW.md).
- **Current technical blockers:** none observed after the corrected normal deployment and live recording check. The OIDC mismatch was resolved. Remaining work includes evaluating additional recordings and study-guide quality, completing final observability/documentation requirements, and recording the demo before December 7.

## Plan through December 7

1. Finalize and submit this checkpoint with the feature screenshots, workflow evidence, and at least one design draft.
2. Evaluate the updated pipeline across the required recordings; improve weak notes, concepts, or questions using the actual results.
3. Complete the remaining final-submission metrics, alerts, documentation, and comparisons against the assignment rubric.
4. Record the final demo, repeat a live smoke test, and submit the final package by December 7.

## Screenshot evidence

### Track 1 live interface

![Live source-backed notes and a practice question](docs/evidence/track1-live.png)

### Track 1 Application Insights span

![Successful summary span inside the pipeline trace](docs/evidence/track1-trace.png)

### Track 2 successful deployment

![Successful tests followed by a verified Azure deployment](docs/evidence/track2-success.png)

### Track 2 intentional failure gate

![Intentional failing test with deployment skipped](docs/evidence/track2-blocked.png)
