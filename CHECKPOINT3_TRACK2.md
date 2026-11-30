# Track 2 — test-gated GitHub Actions deployment

Verified November 30, 2026. Successful live deployment and an intentional blocked-deployment demonstration are recorded in `CHECKPOINT3.md`. The remaining sections document setup and reproduction.

## What changes

The existing `.github/workflows/tests.yml` becomes **Test and deploy to Azure**. A push to `main` runs offline tests, packages the tested source, uploads that ZIP as the run's artifact, and deploys that artifact to the existing App Service. Pull requests run tests and packaging only. Deployment has `needs: test`; failed tests skip the deployment job. Runs on the same branch are serialized, so deployments do not interrupt one another.

Azure login uses OpenID Connect and a user-assigned identity with Website Contributor scoped to this one web app. The identity trusts only `lukelesinski/lecture-notes-assistant` on `main`. No subscription-wide Contributor assignment or permanent deployment password is used. This identity is for GitHub deployment; it does not change how the app authenticates to Speech or Language.

## 1. Configure Azure once

Download `scripts/setup_github_azure.sh`, upload that file into Azure Cloud Shell, select **Bash**, and run:

```bash
bash setup_github_azure.sh
```

The script reuses the active subscription and verifies the existing web app before creating the identity `lecture-notes-github-ll` in West US. It creates a `github-main` federated credential and a Website Contributor assignment at the web app's scope. It prints three identifiers, not credentials. If any Azure command fails, stop and inspect that error before proceeding.

This repository uses the immutable subject `repo:lukelesinski@143552125/lecture-notes-assistant@1461657455:ref:refs/heads/main`. The first login failed with AADSTS700213 because the original script used a name-only subject. Azure's subject and the saved script now match the actual GitHub token. For another repository, obtain its actual subject instead of reusing these IDs.

## 2. Set GitHub variables

In `lukelesinski/lecture-notes-assistant`, open **Settings → Secrets and variables → Actions → Variables → New repository variable**. Add the printed values under these exact names:

- `AZURE_CLIENT_ID`
- `AZURE_TENANT_ID`
- `AZURE_SUBSCRIPTION_ID`

These workflow references use `vars`, not `secrets`. Leave Speech and Language keys and `APPLICATIONINSIGHTS_CONNECTION_STRING` in the existing App Service environment settings. Keep the existing `SCM_DO_BUILD_DURING_DEPLOYMENT=true` and `bash startup.sh` startup command. Do not enable an additional workflow in Deployment Center.

## 3. Install this update locally

Extract the update ZIP and place `lecture-notes-track2-update` in your home folder using Finder. In VS Code's terminal:

```bash
rsync -av ~/lecture-notes-track2-update/ ~/lecture-notes-assistant/
cd ~/lecture-notes-assistant
source .venv/bin/activate
APPLICATIONINSIGHTS_CONNECTION_STRING="" python -m unittest discover -s tests -v
```

The update ZIP adds/changes only the workflow, packaging and verification/setup scripts, this checklist, the Track 2 design draft, and the deployment verification tests. Keep all the Track 1 code already installed in the project.

Before staging, confirm ignored credential/package files are not tracked:

```bash
git ls-files -- .env deployment.zip
git status --short
```

The first command should produce no output. This check alone does not establish that no credential exists elsewhere or in history; also review the full staged diff locally for pasted keys. Do not paste credential values into chat or commit them.

Stage the specific Track 1/2 files, inspect `git diff --cached`, and commit/push only after the variables are configured. Include new `summary_service.py`, `source_study_guide.py`, `tests/test_track1.py`, `tests/test_deployment.py`, and the new scripts and docs. Do not stage `.env`, recordings, virtual environments, or ZIPs.

## 4. Check the first automated deployment

GitHub **Actions → Test and deploy to Azure → newest run** should show **Test and package** and then **Deploy and verify** as green. `scripts/package.py` writes `static/release.json` into the CI artifact with that run's Git commit and run ID. It does not modify the local source tree. The post-deployment script checks `/health`, audio-conversion availability, required setting-presence flags and telemetry export, and that `/static/release.json` matches the run's commit. A healthy old deployment does not pass this check.

The smoke check does not process audio or prove Azure credentials work. After green deployment, submit one recording on the live HTTPS URL, verify source playback/highlighting, and confirm the matching trace in Application Insights. Save the successful run's URL and commit SHA.

## 5. Demonstrate that failure blocks deployment

In Actions, choose **Run workflow**, branch `main`, and check **Intentionally fail a demo test so deployment is skipped**. This manually selected demonstration runs the normal tests and then one explicitly labeled intentional failing test. Capture the red **Test and package** job and skipped **Deploy and verify** job, along with the intentional-failure log. It never reaches Azure login or deployment. It is not evidence of an application defect.

Then run again with the option unchecked, or make the next normal push, and capture the successful deployment. Default pushes never enable the intentional failure. Link both runs in the Feature Design Record.

## Evidence and limits

- Screenshot: successful workflow graph showing tests before deployment, same run and commit.
- Screenshot: optional failure demonstration showing deployment skipped.
- Live URL and one recording successfully processed after the automated deployment.
- Release marker: `https://lecture-notes-assistant-ll-cvh2frdydwhdftg5.westus-01.azurewebsites.net/static/release.json`.
- Complete `docs/FEATURE_TRACK2_DRAFT.md` with real run links and results.

There is no automatic rollback, and F1 does not provide a deployment slot for this setup. Future work includes deployment approvals, dependency locking, broader evaluation recordings, and rollback. Current credentials, remote API connectivity, output quality, and SLOs need checks beyond offline tests. The repo currently has no additional deploy workflow; if that changes, remove or disable duplicates so all deployments remain test-gated.

References:

- https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions
- https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential
- https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-jobs
