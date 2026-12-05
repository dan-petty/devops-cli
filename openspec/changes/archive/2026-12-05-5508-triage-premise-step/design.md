# Design: #5508 Triage premise step

## Goals / Non-Goals
- **Goals**: Catch deterministic premise failures immediately after intake via GitHub API reads (cap 5, zero clones), run proven rules before shadow Jev, attempt 1 mechanical repair before recording `premise_reject`, preserve verdicts across refine writes via `outside_hash`, guard stage start against re-judging, and default to `mode="plan"`.
- **Non-Goals**: Do not auto-close issues, do not add a 19th row to `DEFAULT_DUE_TABLE`, and do not enable `on` mode on `premise.verdict` before 30 confirmed shadow cases.

## Rejected alternatives
- **Add a new row to `DEFAULT_DUE_TABLE`**: rejected, because `tests/telemetry/test_roadmap_row_seconds.py:260` fixes `DEFAULT_DUE_TABLE` at 18 rows and #5508 assigns the step to `_run_intake_adapter` (`src/devops_cli/roadmap/run.py`) until the triage unit #4567 ships.
- **Clone the repository per candidate item**: rejected, because `RoadmapStore.repository_file` and `store.issue` (`src/devops_cli/roadmap/stores/store.py:1636`) inspect cited files and dependencies over the API with zero subprocess clones.
