# Proposal: #7794

## Why

In `src/devops_cli/github/onboard/template_pr.py`, `_read_checks` inspects every completed check run on the template pull request head SHA without selecting the latest run per check (`latest_run_of_each_check`, #5383). When GitHub Actions creates an older `cancelled` check run and a newer `success` check run for the same check name on the same head SHA (observed live on `dan-petty/infra#260`), Row 9 marks the check as failed and skips Rows 10 and 11. Closes #7794.

## What Changes

- Filter paginated check runs in `_read_checks` (`src/devops_cli/github/onboard/template_pr.py`) through `latest_run_of_each_check` from `devops_cli.github.check_verdict` before computing `ended`, `passed`, `successful`, `skipped`, and `failed`.
- Add unit tests in `tests/github/onboard/test_onboard_rows.py` covering a newer `success` replacing an older `cancelled` run and a newer `failure` replacing an older `success` run.
- Add a requirement to `openspec/specs/repos-onboard/spec.md` for Row 9 latest-run check evaluation.

## Capabilities

- `repos-onboard` (modified): Row 9 evaluates each check by its latest run using `latest_run_of_each_check`.

## Impact

- `devops repos onboard --confirm` and `--plan` no longer fail Row 9 or skip Rows 10 and 11 when an earlier check run on the same head SHA was cancelled or failed and a newer run of that check passed.
- Rollback: `git revert`.

## Feasibility

- Verified `src/devops_cli/github/onboard/template_pr.py:112-135` reads raw paginated check runs with no latest-run filtering.
- Verified live check runs on `dan-petty/infra#260` head commit include `id: 141425613840` (`conclusion: "cancelled"`, `started_at: "2026-11-29T17:11:39Z"`) and `id: 141425615234` (`conclusion: "success"`, `started_at: "2026-11-29T17:11:41Z"`).
- Verified `devops_cli.github.check_verdict.latest_run_of_each_check` (#5383) exists at `src/devops_cli/github/check_verdict.py:243-261`.

## Existing Tool Considered

Reuses the existing repository helper `latest_run_of_each_check` (`src/devops_cli/github/check_verdict.py:243-261`) rather than reimplementing timestamp selection. No external tool applies. Estimated cost: ~2k tokens, ~10 minutes.
