# Proposal: Run gitleaks in the commit hook and in CI

## Issue

Closes #7221.

## Why

No commit hook or required CI step fails on leaked secrets: `.pre-commit-config.yaml` only runs `detect-private-key`, and `.github/workflows/ci.yml` writes a SARIF report without failing on findings.

## What Changes

- Add `.gitleaks.toml` extending the default gitleaks rules and allowlisting test paths, fixtures, and historical secret-masking specs containing synthetic tokens.
- Add a local `gitleaks` hook (`language: system`) to `.pre-commit-config.yaml` running `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` at the `pre-commit` stage.
- Install `gitleaks` via `./.github/actions/devtools-commands` in the `Static Analysis` job of `.github/workflows/ci.yml` and scan the pull request commit range (`${BASE_SHA}..${HEAD_SHA}`) with `--config .gitleaks.toml`, failing on findings.
- Update `_devtools("gitleaks", ...)` in `src/devops_cli/roadmap/runner_tools.py` with `"gate:static"` and `"hook:gitleaks"`.

## Capabilities

### New Capabilities

- `ci-gitleaks`: Enforces secret scanning with gitleaks at `pre-commit` and over the pull request commit range in `Static Analysis`, using `.gitleaks.toml` to allowlist test fixtures.

## Impact

- `.gitleaks.toml`
- `.pre-commit-config.yaml`
- `.github/workflows/ci.yml`
- `src/devops_cli/roadmap/runner_tools.py`
