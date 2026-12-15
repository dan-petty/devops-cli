# Proposal: #7077

## Why
Roadmap job grades and outcome logs previously lacked a persistent per-item attempt counter across unit checkouts and row retries, and `implement` carried a dead `extensions` limit.

## What Changes
- Add `<job>.attempts` (`ATTEMPTS`) to all five checkout record key enums in `src/devops_cli/roadmap/stores/store.py` and wire attempt incrementing and success-resetting through `src/devops_cli/roadmap/checkout.py`.
- Emit `attempt=<n>` on checked-out job result lines across `stage`, `implement`, `refine`, `alternatives`, and `intake`, omitting `attempt` for person-started runs with `known=False`.
- Pass the item attempt counter into `ensure_agent_run_context` in `stage_job_phases.py` and `refine.py`.
- Record `fix_checks_attempt` and `fix_conflict_attempt` alongside `attempt` in `fix_checks_row.py`, update `job_result.py` first-pass and limit rules, and regenerate `docs/roadmap/job-success.md`.

## Capabilities
- `roadmap-job-grades`: persistent per-item attempt counter across unit checkouts and row retries.

## Impact
- `src/devops_cli/roadmap/` (`stores/store.py`, `checkout.py`, `job_result.py`, `fix_checks_row.py`, `stage.py`, `stage_job.py`, `stage_job_phases.py`, `stage_submit.py`, `implement/implement_submit.py`, `refine.py`, `alternatives.py`, `intake.py`) and `docs/roadmap/job-success.md`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/checkout.py`, `src/devops_cli/roadmap/job_result.py`, and existing unit tests.

## Existing Tool Considered
No external library manages this repository's issue-body record checkout counters and job-result taxonomy; extending the existing roadmap checkout and grade modules takes about 25k tokens and 2 hours.
