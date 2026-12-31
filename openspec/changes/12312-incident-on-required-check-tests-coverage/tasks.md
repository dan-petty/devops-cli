# Tasks

## 1. Restore the devtools image reference

Kind: other (workflow and Dockerfile pin change; no test of manifest or config values).
Reads: `.devcontainer/Dockerfile:10`, `Dockerfile:16`, `.github/workflows/ci.yml:154`, `.github/workflows/design-tokens.yml:50`, `.github/workflows/pr-checks.yml:39`, `.github/workflows/rule-pack.yml:42`, `.github/actions/devtools-commands/action.yml:1-70`, `.github/renovate.json:103`, `tests/invariants/test_workflow_contracts.py:77`. Changes: the six files with the devtools reference.

- [ ] 1.1 In `.devcontainer/Dockerfile`, `Dockerfile`, `.github/workflows/ci.yml`, `.github/workflows/design-tokens.yml`, `.github/workflows/pr-checks.yml` and `.github/workflows/rule-pack.yml`, replace each `ghcr.io/dan-petty/devtools:1.25.2@sha256:366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f` with `ghcr.io/dan-petty/devtools:1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497`. Change no other line. Do not edit `.github/actions/devtools-commands/action.yml` and add no `--no-cache`.
  - Verification: `$ git grep -n -E 'ghcr\.io/dan-petty/devtools:[^@ ]+@sha256:[0-9a-f]{64}' -- Dockerfile .devcontainer/Dockerfile .github/workflows` prints six lines, all with `1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497`
  - Verification: `$ git grep -q '366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f' -- Dockerfile .devcontainer/Dockerfile .github; test $? -eq 1` exits 0 with no line and fails on a git error
- [ ] 1.2 Check the restored references with the repository validators and the existing pin invariant.
  - Verification: `$ uv run pre-commit run check-yaml --all-files --hook-stage manual`
  - Verification: `$ uv run pre-commit run actionlint --all-files --hook-stage manual`
  - Verification: `$ uv run pre-commit run zizmor --all-files --hook-stage manual`
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_workflow_contracts.py`

## 2. Validate the change folder

Kind: other.
Reads: `openspec/config.yaml`. Changes: none.

- [ ] 2.1 Run the strict validation of the change folder. The command exits 0 and prints no INFO line.
  - Verification: `$ openspec validate 12312-incident-on-required-check-tests-coverage --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12312-incident-on-required-check-tests-coverage` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops gh api 'repos/dan-petty/devops-cli/commits/main/check-runs?per_page=100' --jq '.check_runs[] | select(.name == "Tests & Coverage") | .conclusion'` and post in one comment on #12312 the conclusion and whether the six shard jobs completed the step `Copy promtool and kubectl from the devtools image`.
