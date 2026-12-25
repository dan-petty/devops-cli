# Tasks

## 1. The template

Kind: workflows. Changes: `.copier-answers.yml`, `.github/workflows/labels.yml`, `.github/workflows/private-data.yml`, `.github/workflows/release.yml`.

- [x] 1.1 `.copier-answers.yml`, `labels.yml`, `private-data.yml` and `release.yml` come from the template v0.25.0
  - Verification: `$ uvx --from copier==9.19.2 copier update --vcs-ref v0.25.0 --skip-answered --defaults --trust` changes no file.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`

## 2. The check of the squash message

Kind: deletion. Changes: `.github/scripts/`, `.github/workflows/pr-checks.yml`, `package.json`, `package-lock.json`, `CONTRIBUTING.md`, `docs/SDLC.md`, `docs/adr/0067-release-please-arms-auto-merge-without-a-poller.md`, `tests/invariants/test_workflow_contracts.py`.

- [x] 2.1 No file names `@conventional-commits/parser` or `check-squash-message.mjs`, except the changelog and the plans
  - Verification: `$ ! git grep -n -e 'conventional-commits/parser' -e 'check-squash-message' -- . ':!openspec/changes' ':!CHANGELOG.md'`
- [x] 2.2 The lock file agrees with `package.json`, and the contract tests pass
  - Verification: `$ npm ci --ignore-scripts`
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py tests/github/test_release_title.py -q`

## Workflow follow-up

- Pending an agent: after the merge, read the log of the next Release run with `uv run devops gh run view <run id> --log`. It names release-please 17.13.1 and holds no line `commit could not be parsed`. Post both results on the item.
- #9839 drops its criteria about the parser and about `pr-squash-message-check`.
- dan-petty/devtools can drop `@conventional-commits/parser`, which it got only for this check (dan-petty/devtools#360).
- The rule against a `Refs #` line at the end of a body (#9517) has no reason left in this repository. A new issue decides whether it stays for repositories with an older release-please.
