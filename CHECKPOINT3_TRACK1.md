# Track 1 update — local test and deployment checklist

This update extends the working Checkpoint 2 application. It does not finish Track 2 CI/CD.

## Install and run locally

Extract the ZIP. In Finder, copy the extracted `lecture-notes-track1-update` folder into your home folder (Command + Shift + H). The ZIP contains changed/new project files only; it does not contain `.env`, `.venv`, or `.git`.

Stop a running local server with Control + C, then run:

```bash
rsync -av ~/lecture-notes-track1-update/ ~/lecture-notes-assistant/
cd ~/lecture-notes-assistant
source .venv/bin/activate
APPLICATIONINSIGHTS_CONNECTION_STRING="" python -m unittest discover -s tests -v
env -u AZURE_SPEECH_KEY -u AZURE_SPEECH_REGION python -m uvicorn main:app --reload
```

The temporary blank connection string applies only to the test command. The restarted app still loads the existing `.env`. Existing dependencies are sufficient; no new Azure resource, key, or paid plan is required by the code.

Open http://127.0.0.1:8000/ and submit `lecture-test-1.m4a`.

## Check these behaviors

- The Source-backed study guide section reports Azure-selected notes and source-link counts.
- Notes show three or fewer key sentences rather than the entire transcript.
- Open a source passage for a note and use Listen from to check its location in the original audio. The containing-segment fallback is explicitly labeled.
- Use Highlight in transcript; the exact supporting passage should be highlighted.
- Open a practice question, answer it, reveal the answer, and verify its supporting passage.
- Check that explicit lecture definitions are distinguished from contextual examples.
- Confirm the spoken recap still plays.
- Try a recording with fewer than 25 words; it should report limited material rather than claim a completed Azure summary or fabricate three questions.

The questions are source-based rules, not generative AI. Notes are Azure-selected original sentences, not paraphrases. Review content against the audio before using it to study.

## Deploy after the local check passes

Regenerate the package; an older deployment.zip does not contain the new modules:

```bash
python scripts/package.py
```

Upload the newly generated deployment.zip to Azure Cloud Shell and run there:

```bash
az webapp deploy --resource-group lecture-notes-rg --name lecture-notes-assistant-ll --src-path deployment.zip --type zip
```

Use the same App Service settings and `bash startup.sh`. Visit the existing live HTTPS URL, confirm `/health` shows version `0.3.0`, and repeat the source-link and question checks there.

## Evidence for Checkpoint 3

Take a screenshot or short clip showing the live URL and the new source-backed guide. Expand at least one source passage and demonstrate audio playback or transcript highlighting. Confirm the feature appears on the live site; a localhost screenshot alone is insufficient.

In `lecture-notes-insights` > Logs, KQL mode:

```kusto
dependencies
| where timestamp > ago(24h)
| where name == "feature.study_guide_summary"
| project timestamp, name, duration, operation_Id, success, customDimensions
| order by timestamp desc
```

Use the matching operation ID to open the end-to-end waterfall. The new feature span should appear inside `stage.language_analysis`. Numeric metrics include `study_guide_summary_ms`, `study_guide_note_count`, `study_guide_source_link_count`, and `study_guide_question_count`.

`docs/FEATURE_TRACK1_DRAFT.md` is the initial Feature Design Record. Its Evidence section is intentionally pending until the live test and screenshots are captured. Personalize the build notes with actual results.

After testing, commit/push the changed files, including the new Python modules and test file. The existing GitHub workflow should run the offline tests. Track 2 still requires a deployment job gated on those tests, plus successful and blocked-deployment evidence.
