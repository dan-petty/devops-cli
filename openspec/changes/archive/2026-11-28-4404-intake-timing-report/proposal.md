# Proposal: #4404

## Why
`devops roadmap intake` takes 4 to 5 minutes per issue, and there is no built-in way to measure time across intake's six phases (`read`, `parse`, `embed`, `neighbour`, `model`, `write`) per run or summarize multiple runs with their medians.

## What Changes
- Add six intake `StepName` members (`read`, `parse`, `embed`, `neighbour`, `model`, `write`) to `src/devops_cli/roadmap/failure.py` and update `StepName` enum tests in `tests/roadmap/test_roadmap_failure.py` and `tests/telemetry/test_roadmap_intake_implement_metrics.py`.
- Add `src/devops_cli/roadmap/intake/timing.py` with `IntakeTiming` (recording phase durations via `devops_cli.core.clock.monotonic` and `observe_step(repo, "intake", StepName(phase))`), `append_timing_record`, `TimingRecord`, and `render_timing_report`.
- Instrument `plan_intake` and `apply_intake` in `src/devops_cli/roadmap/intake/intake.py` across the six non-overlapping phases (`read`, `parse`, `embed`, `neighbour`, `model`, `write`), storing `timing` (`compare=False`) on `IntakePlan`.
- Add `--timing-json <path>` to `devops roadmap intake` and add `devops roadmap intake-timing <path>` (`@dry_run_class("no-external-request")`) in `src/devops_cli/commands/roadmap_jobs.py` / `roadmap_items.py` / `roadmap.py` and `HELP.roadmap` in `src/devops_cli/lang/en/help.py`.
- Add `docs/roadmap/intake-timing.md` and regenerate CLI reference docs.

## Capabilities
- `roadmap-intake-timing`: Measures intake's six phases via `observe_step`, writes optional JSONL timing records, and renders a multi-run Markdown report with medians.

## Impact
- `src/devops_cli/roadmap/failure.py`
- `src/devops_cli/roadmap/intake/timing.py` (new)
- `src/devops_cli/roadmap/intake/intake.py`
- `src/devops_cli/commands/roadmap_jobs.py`
- `src/devops_cli/commands/roadmap_items.py`
- `src/devops_cli/commands/roadmap.py`
- `src/devops_cli/lang/en/help.py`
- `docs/roadmap/intake-timing.md` (new), `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`, `docs/TELEMETRY.md`
- `tests/roadmap/intake/test_roadmap_intake_timing.py` (new)
- `tests/roadmap/test_roadmap_failure.py`
- `tests/telemetry/test_roadmap_intake_implement_metrics.py`

## Feasibility
Confirmed against `src/devops_cli/roadmap/step_metrics.py` (`observe_step`), `src/devops_cli/roadmap/failure.py` (`StepName`), `src/devops_cli/core/clock.py`, and `src/devops_cli/roadmap/intake/intake.py` (`plan_intake`, `apply_intake`, `_Planner`).

## Existing Tool Considered
OpenTelemetry via `observe_step` (`src/devops_cli/roadmap/step_metrics.py`) sends `devops_cli_roadmap_step_seconds` samples to Prometheus and uses the `clock.monotonic` seam so tests need no sleeps. Adding a thin JSONL recorder and Markdown reporter reuses `observe_step` without adding external dependencies.
