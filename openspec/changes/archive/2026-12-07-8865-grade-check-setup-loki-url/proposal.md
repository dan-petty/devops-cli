# Proposal: #8865

## Why

In `run_grade_check`, `resolve_loki_url()` and `get_github_session()` run before the `try` block, so setup failures raise without emitting a `grade_check` `result=failed` line for `devops roadmap eval grades`. In `dry_run_grade_check`, the Loki query is planned with `planned_session_read`, which renders an `api.github.com` URL instead of the configured Loki base URL.

## What Changes

- Move `resolve_loki_url()` and `get_github_session()` calls (and grade evaluation/apply steps) inside the `try` block of `run_grade_check` in `src/devops_cli/roadmap/steps/grade_check.py` so any `DevOpsCLIError` logs `result=failed` before re-raising.
- Plan the Loki query in `dry_run_grade_check` as a `PlannedRequest` targeting `<loki_url>/loki/api/v1/query?...` from `--loki-url` or `loki.url`.
- Add unit tests for setup failure logging and CLI/unit dry-run Loki URL planning in `tests/roadmap/steps/test_roadmap_step_grade_check.py`.

## Capabilities

### Modified Capabilities
- `roadmap-grade-check`: Log `result=failed` on `run_grade_check` setup failures and plan the Loki query URL directly in `dry_run_grade_check`.

## Impact

- Ensures failed `grade-check` setup runs emit a `grade_check` failure metric/result line and accurate `--dry-run` output.

## Feasibility

Verified directly at `src/devops_cli/roadmap/steps/grade_check.py:800-839` and `:947-986`.

## Existing Tool Considered

Reuses the existing `PlannedRequest`, `log_job_result`, and `try/except DevOpsCLIError` pattern in `src/devops_cli/roadmap/steps/grade_check.py`; no new tool needed (~10k tokens).
