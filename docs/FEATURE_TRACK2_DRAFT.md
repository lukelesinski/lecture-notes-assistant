# Feature Design Record — automated tests and Azure deployment

**Draft, November 30, 2026. Successful deployment and blocked-deployment evidence captured.**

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

AI assistance prepared the workflow, scoped identity setup script, package metadata, deployment verification script, and offline checks. I configured the Azure identity and GitHub variables and ran the workflow. The initial login failed because the setup used a name-only OIDC subject; GitHub presented an immutable subject containing numeric owner and repository IDs. Correcting Azure's credential and the saved script resolved the mismatch. Forty offline tests passed. A recording still processed successfully after deployment, with working source playback and highlighting.

## Evidence

- [Initial successful deployment](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46520282685), commit `7d0463f`: tests and deployment passed; the run summary verifies live health, runtime configuration, and the published commit.
- [Intentional failure demonstration](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46522222887): the explicitly selected demo test failed and deployment was skipped. This was not an application defect.
- [Successful push after saving the identity fix](https://github.com/lukelesinski/lecture-notes-assistant/actions/runs/46522796766), commit `85cfcfd`: both jobs passed normally.
- Screenshots: [successful workflow](evidence/track2-success.png) and [blocked deployment](evidence/track2-blocked.png). The first screenshot shows the initial successful commit; the final successful run is linked above.

## Limitations and next steps

Offline tests use mocks and cannot prove remote services, quotas, or educational quality. The smoke check verifies health and commit identity but does not process a recording. The app's Speech/Language authentication still uses keys; the deployment identity is not an application Key Vault integration. This F1 setup has no deployment slot or automatic rollback. Next steps include locking dependencies, adding rollback, and checking the pipeline with all evaluation recordings.
