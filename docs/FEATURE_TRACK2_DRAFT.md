# Feature Design Record — automated tests and Azure deployment

**Draft, November 30, 2026. First live workflow run and evidence pending.**

## What and why

The original release process required manually creating a ZIP, uploading it to Cloud Shell, and running a deployment command. That could publish older code or omit new modules. This extension runs offline checks for every pull request and push to main, then deploys the tested artifact on main. A failed test prevents deployment. Release evidence identifies the exact deployed commit.

## Azure services

The workflow reuses Azure App Service Linux F1 and the existing Speech, Language, and Application Insights resources. It adds one user-assigned managed identity with a GitHub federated credential and Website Contributor scoped to the existing web app. OpenID Connect exchanges a GitHub token for short-lived Azure access; the workflow needs no permanent Azure deployment secret. GitHub stores three non-secret identifiers as repository variables. Speech/Language keys remain server settings. No new hosting plan or pricing-tier upgrade is required; runner minutes and artifact storage follow the repository's GitHub plan, and Azure resource usage retains its existing billing rules.

## Design

1. GitHub checks out the requested commit and installs Python 3.12 dependencies.
2. Offline unit tests run without Azure credentials or telemetry export.
3. The package script includes only allowlisted runtime files and stamps the CI artifact with its commit and run ID.
4. A separate deployment job depends on successful tests and runs only for main pushes or a manual main run.
5. Azure login uses OIDC; the tested ZIP is downloaded from the same run and deployed to the existing web app.
6. An HTTPS smoke check confirms runtime readiness and a matching release marker, rejecting a healthy old commit.
7. A manually selected, explicitly labeled failing-test demonstration can verify that deployment is skipped.

## Build notes

AI assistance prepared the workflow, scoped identity setup script, package metadata, deployment verification script, and offline checks. The existing workflow is extended rather than adding a parallel deployment path. Local checks cover stale release rejection and missing runtime configuration. Azure identity setup, GitHub variable configuration, the first deployment, and full audio processing require live verification.

## Evidence

**Pending:** add the successful workflow URL, deployed commit SHA, screenshot of both green jobs, and the live recording result. Add the intentional-failure run link showing the dependent deployment job skipped. Include a live `/static/release.json` result matching the workflow commit. Screenshots and run links must come from actual executions.

## Limitations and next steps

Offline tests use mocks and cannot prove remote services, quotas, or educational quality. The smoke check verifies health and commit identity but does not process a recording. The app's Speech/Language authentication still uses keys; the deployment identity is not an application Key Vault integration. This F1 setup has no deployment slot or automatic rollback. Next steps include locking dependencies, adding rollback, and checking the pipeline with all evaluation recordings.
