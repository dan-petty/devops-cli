# pr-squash-message-check Specification

## Purpose

Ensure every pull request squash commit message can be parsed by `release-please` before merge by validating the rendered message (or `BEGIN_COMMIT_OVERRIDE` block) with `@conventional-commits/parser` in the `Semantic PR title` check (#8724).

## Requirements

### Requirement: Parse the pull request squash message
The check script SHALL build the squash message from `PR_TITLE`, `PR_NUMBER`, and `PR_BODY` (or use only the `BEGIN_COMMIT_OVERRIDE` block when present) and parse it with pinned `@conventional-commits/parser` `0.4.1`, exiting 1 with the parser error and offending line on failure.

#### Scenario: Unparseable PR body fails with line and column
- **WHEN** `PR_BODY` has an unparseable line such as `sum_over_time((<query>)...)` and `.github/scripts/check-squash-message.mjs` runs
- **THEN** the script exits 1 and prints the parser error location and offending line text

#### Scenario: Override block bypasses body outside the block
- **WHEN** `PR_BODY` contains a valid `BEGIN_COMMIT_OVERRIDE` block and an unparseable line outside it
- **THEN** `.github/scripts/check-squash-message.mjs` exits 0 with no error output

### Requirement: Run the squash check in PR Checks
The `semantic-title` job of `.github/workflows/pr-checks.yml` SHALL set up Node from `.node-version`, install dependencies with `npm ci --ignore-scripts`, run `node --test .github/scripts/check-squash-message.test.mjs`, and run `.github/scripts/check-squash-message.mjs`.

#### Scenario: Required check passes workflow and security linters
- **WHEN** `actionlint`, `zizmor`, and `osv-scanner` run on `.github/workflows/pr-checks.yml` and `package-lock.json`
- **THEN** all checks exit 0 with zero findings

### Requirement: Release title CLI runs with Python stdlib only
`devops_cli.github.release_title.main()` SHALL accept `--config` defaulting to `release-please-config.json`, import no third-party packages so it runs under `python -S` with `PYTHONPATH=src`, exit 1 on hidden types with runtime code, and exit 0 printing the release decision on releasable types.

#### Scenario: Release title runs under python -S without a virtual environment
- **WHEN** `uv run pytest tests/github/test_release_title.py` runs `python -S -m devops_cli.github.release_title` with `PYTHONPATH=src`
- **THEN** `--help` lists `--config` and `release-please-config.json`, hidden types exit 1 without `ModuleNotFoundError`, and releasable types exit 0 printing the release decision
