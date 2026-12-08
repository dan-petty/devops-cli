# Proposal: #9134

## Why
Several GitHub Actions workflows in `devops-cli` duplicate existing required checks, run heavy image tests on pull requests and daily schedules that already run during release publication, or poll on overly frequent schedules. Removing non-essential workflows and throttling heavy schedules cuts CI runner minutes without weakening any required ruleset check (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`).

## What Changes
- Remove duplicate `.github/workflows/pr-title.yml` (keep `pr-checks.yml`, which owns the required `Semantic PR title` check).
- Remove `.github/workflows/incident-drill.yml` (covered by unit tests in `tests/roadmap/test_roadmap_incident.py`) and `.github/workflows/defect-pr-hardening-audit.yml` (advisory post-merge report).
- Restrict `.github/workflows/service-image-test.yml` and `.github/workflows/devcontainer-image.yml` to `workflow_dispatch:` only; release publication in `publish.yml` still builds, smoke-tests, and scans all images on release.
- Change `.github/workflows/image-rescan.yml` from daily (`45 4 * * *`) to weekly Monday (`45 4 * * 1`).
- Change `.github/workflows/release-merge.yml` from every 6 hours (`0 */6 * * *`) to daily at 06:00 UTC (`0 6 * * *`).
- Remove the non-required 3-runner `changed-tests` and `changed-tests-result` jobs from `.github/workflows/ci.yml`.
- Update `tests/roadmap/implement/test_roadmap_implement_title_sync.py` to read scopes from `.copier-answers.yml` instead of the deleted `.github/workflows/pr-title.yml`.
- Update `CONTEXT.md`, `CONTRIBUTING.md`, `RELEASE_CYCLE.md`, `docs/SDLC.md`, `src/devops_cli/release/merge_candidate.py`, and living OpenSpec specs to match.

## Capabilities
- `ci-image-scan`: weekly Monday image rescan schedule.
- `release-scheduled-merge`: daily scheduled auto-merge safety net.
- `ci-job-time`: remove `changed-tests` reference.

## Impact
- Reduces PR and scheduled GitHub Actions runner usage while preserving all three required `main` ruleset checks (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`) and release-time verification in `publish.yml`.

## Feasibility
Confirmed against the live `main` ruleset (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`), `tests/invariants/test_workflow_contracts.py`, and `tests/roadmap/test_roadmap_incident.py`.

## Existing Tool Considered
Native GitHub Actions workflow triggers (`workflow_dispatch`, weekly/daily `cron`) and existing pytest/actionlint/zizmor checks cover this change with no new tool needed.
