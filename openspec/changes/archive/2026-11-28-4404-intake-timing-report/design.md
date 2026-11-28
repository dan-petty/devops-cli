# Design: #4404

## Context
`observe_step(repo, row, step)` in `src/devops_cli/roadmap/step_metrics.py` times a step using `devops_cli.core.clock.monotonic()` and emits to `devops_cli_roadmap_step_seconds`.

## Decisions
1. Add `READ = "read"`, `PARSE = "parse"`, `EMBED = "embed"`, `NEIGHBOUR = "neighbour"`, `MODEL = "model"`, and `WRITE = "write"` at the end of `StepName` in `src/devops_cli/roadmap/failure.py`.
2. Implement `IntakeTiming` in `src/devops_cli/roadmap/intake/timing.py`:
   - Holds `phases: dict[str, float]` pre-initialized to `0.0` for all six phases, `started_at: datetime`, and `total` elapsed seconds when finalized.
   - Provides context manager `phase(name, repo)` wrapping `with observe_step(repo, "intake", StepName(name))` and accumulating monotonic deltas per phase without nesting.
   - `append_timing_record(path, record)` appends one JSON object line with `phases`, `total`, `model`, `host`, and `started_at`.
   - `render_timing_report(path)` loads JSON lines, computes `other = max(0.0, total - sum(phases.values()))` for each run, prints a Markdown table with columns `run`, `read`, `parse`, `embed`, `neighbour`, `model`, `write`, `other`, `total`, plus a `median` row using `statistics.median`.
3. Add `timing: IntakeTiming | None = field(default=None, compare=False)` on `IntakePlan` so existing plan-equality tests remain unaffected while `apply_intake` automatically records `write` into `plan.timing`.
4. Add `--timing-json` to `intake_cmd` and add `intake_timing_cmd` (`intake-timing`) with `@dry_run_class("no-external-request")` referencing `docs/roadmap/intake-timing.md`.
