# Tasks

## 1. Workflows

- [x] 1.1 Remove the top-level `env` block of `.github/workflows/scorecard.yml`, add the comment that gives the reason, set `fail_on_publish_error: true`, and run the upload step also after a failed analysis.
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 1.2 Delete `.github/workflows/codeql.yml`.
  - Verification: `$ ! git grep -n 'codeql.yml' -- .github`

## 2. Documents

- [x] 2.1 Name the CodeQL default setup, not `codeql.yml`, in `docs/guidelines/production-readiness.md`.
  - Verification: `$ ! git grep -n 'codeql.yml' -- docs/guidelines`
- [x] 2.2 Give the spec delta of `ci-openssf-scorecard`.
  - Verification: `$ uv run devops openspec check`

- After the merge: start `scorecard.yml` by hand on `main`, and read the log. It shows `Publication enabled: true` and holds no `Unable to POST scorecard results to webapp`.
