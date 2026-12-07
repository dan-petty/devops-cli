# Proposal: #8890

## Why
`effective_new_issue_cap` in `src/devops_cli/roadmap/finding_issues.py` adds a bonus of 3 when a job issue closed as completed after `last_run`, allowing up to 6 new issues in one run, and stores the run, weekly, and per-issue caps as constants (`CONST_ROADMAP_FINDING_ISSUE_RUN_CAP`, `CONST_ROADMAP_FINDING_ISSUE_WEEKLY_CAP`, `CONST_ROADMAP_FINDING_ISSUE_MAX_FINDINGS`) rather than settings. That violates ADR 0048 (`docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md`), which keeps new-issue caps hard (no progress extension) and moves job limits into `roadmap.<row>.*` settings.

## What Changes
- Remove the completed-since-last-run bonus from `effective_new_issue_cap` so the run cap is `min(issue_limit, max(0, weekly_issue_limit - weekly_created))`.
- Move the 3 caps from `src/devops_cli/config/constants.py` into `src/devops_cli/config/defaults.py` (`DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT = 3`, `DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT = 10`, `DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT = 20`) and expose them under `roadmap.finding_issues` in `src/devops_cli/config/settings.py` with `ge=1` and ceiling `4 * default`.
- Keep the 7-day rolling window and 30-day search window as constants (`kept`).
- Update `openspec/specs/roadmap-finding-issues/spec.md`, `tests/roadmap/test_finding_issues.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/config/test_roadmap_job_limit_settings.py`, and generated configuration docs (`docs/CONFIGURATION.md`, `docs/ENV_VARS.md`).

## Capabilities
- `roadmap-finding-issues`: Hard per-repository run, weekly, and per-issue finding caps configured via `roadmap.finding_issues.*`.

## Impact
- `effective_new_issue_cap` and `plan_finding_issues` honor configured settings (and `DEVOPS_CLI_ROADMAP_FINDING_ISSUES_*` overrides) without exceeding hard caps.
- Removes `CONST_ROADMAP_FINDING_ISSUE_RUN_CAP`, `CONST_ROADMAP_FINDING_ISSUE_WEEKLY_CAP`, and `CONST_ROADMAP_FINDING_ISSUE_MAX_FINDINGS`.

## Feasibility
Confirmed against `origin/main`:
- `src/devops_cli/roadmap/finding_issues.py:355-382` sets `bonus = CONST_ROADMAP_FINDING_ISSUE_RUN_CAP` when a completed issue matches `last_run`.
- `src/devops_cli/config/constants.py:1501-1503` defines the 3 cap constants and `tests/roadmap/test_roadmap_limit_classes.py:820-831` marks them `kept`.

## Existing Tool Considered
Pydantic settings in `src/devops_cli/config/settings.py` (with `Variable()` annotations and `CONST_ROADMAP_LIMIT_CEILING_FACTOR` bounds) cover all configuration, environment override, and doc-generation needs; no new library is needed.
