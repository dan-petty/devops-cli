# Tasks

## 1. Call the shared retention workflow

Kind: configuration. Reads: `.github/workflows/ghcr-retention.yml` of dan-petty/github-workflows at v0.22.16. Changes: `.github/workflows/ghcr-retention.yml`.

- [x] 1.1 The job calls the shared workflow at the commit of v0.22.16 with the packages, the 30 days, the tags to keep and `dry-run`, grants only `packages: write` and sets no `delete-tags`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_workflow_contracts.py`
- [x] 1.2 No workflow of this repository runs the action or names the rule for `sha256-*` tags
  - Verification: `$ ! git grep -nE 'ghcr-cleanup-action|sha256-\*' -- .github`

## 2. Correct the spec

Kind: documents. Changes: `openspec/specs/ghcr-retention/spec.md`.

- [x] 2.1 The purpose says what stays and what goes. The archive command keeps the purpose of an existing spec, so this paragraph is edited in place
  - Verification: `$ ! git grep -nE 'sha256-\*|bounded|attestation store' -- openspec/specs/ghcr-retention`
  - Verification: `$ uv run pre-commit run openspec-validate --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: after the merge and before the next daily run at 04:00 UTC, run `uv run devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/ghcr-retention.yml/dispatches -f ref=main -f inputs[dry_run]=true` and read the log. The run ends with success, the group `Runtime configuration` shows `dry-run` as true and no `delete-tags`, and no group `Finding ... to delete` names a `v*`, `latest`, `buildcache` or `buildcache-cli` tag. Post the result in one comment on the item. A second agent reviews the list of the log (`SECURITY.md`, Agent steps).
