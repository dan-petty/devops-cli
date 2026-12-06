# Proposal: #8573

## Why
Some Job pod output lines still write plain Rich text or plain `logging.lastResort` text instead of single-line JSON, so Loki labels those lines with level `unknown` and no timestamp. Specifically:
- `publish_phase` in `src/devops_cli/roadmap/implement/implement_phases.py` printed skipped-item reasons with `print_info`.
- `_implement_job` and `_implement_phase` in `src/devops_cli/commands/roadmap_jobs.py` did not enter `job_lines_to_stderr`.
- `fix_checks_cmd` and `fix_conflict_cmd` did not enter `job_lines_to_stderr` and printed error lines with `print_error`.
- `logging.lastResort` kept Python's plain formatter inside `job_lines_to_stderr`, so `_TelemetryLastResortHandler` wrote plain warnings.

## What Changes
- Add `log_job_line` in `src/devops_cli/roadmap/job_result.py` and route `job_lines_to_stderr` fallback warnings (`logging.lastResort`) through `JsonLogFormatter`.
- Replace the Rich `print_info`/`print_error` calls in `implement_phases.py`, `roadmap_step_fix_checks.py`, and `roadmap_step_fix_conflict.py` with `log_job_line`, and wrap `_implement_job`, `_implement_phase`, `fix_checks_cmd`, and `fix_conflict_cmd` in `job_lines_to_stderr`.

## Capabilities
- `log-records`: Ensure Job status lines, `fix-checks`/`fix-conflict` command errors, and `logging.lastResort` fallback warnings inside `job_lines_to_stderr` emit structured JSON lines with `time` and `level`.

## Impact
- `src/devops_cli/roadmap/job_result.py`
- `src/devops_cli/roadmap/implement/implement_phases.py`
- `src/devops_cli/commands/roadmap_jobs.py`
- `src/devops_cli/commands/roadmap_step_fix_checks.py`
- `src/devops_cli/commands/roadmap_step_fix_conflict.py`

## Feasibility
Confirmed against `job_result.py`, `implement_phases.py`, `roadmap_jobs.py`, `roadmap_step_fix_checks.py`, `roadmap_step_fix_conflict.py`, and `logging_bridge.py` on `origin/main` (`78bb16ddd`).

## Existing Tool Considered
Reused Python's standard `logging` module and the existing `JsonLogFormatter` and `job_lines_to_stderr` context manager; no external logging tool or dependency is needed.
