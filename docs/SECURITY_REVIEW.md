# Repository credential review

Reviewed November 30, 2026, at commit `85cfcfd25e2e5bef6110eeb96d354102c8159052`.

## Scope and result

- Gitleaks v8.30.1 default rules scanned all four fetched commits with `--log-opts=--all`: **no leaks found**.
- A separate Gitleaks scan of the current repository directory found **no leaks**.
- `.env` and `deployment.zip` are ignored and are not tracked in the current commit or any of the four fetched commits.
- The tracked `.env.example` is a configuration template. Actual Speech and Language keys are supplied through environment variables, not repository literals.
- GitHub's Azure client, tenant, and subscription IDs are identifiers, not credential values. OIDC provides short-lived deployment access; no deployment password is stored in the workflow.

This is an automated scan of the fetched repository and its available history, not a guarantee that every possible secret format can be detected. Local untracked credentials and other repositories were outside this review.

## Reproduce

With Gitleaks installed, from the repository root:

```bash
gitleaks git --redact=100 --no-banner --log-opts=--all .
gitleaks dir --redact=100 --no-banner .
git ls-files -- .env deployment.zip
git log --all --format='%h' -- .env deployment.zip
```

The two Git path checks produced no output in this review. Keep any local scanner reports redacted and outside the repository.
