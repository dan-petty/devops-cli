# Tasks

## 1. Record intake phase timings and report (behavior)

- [x] 1.1 Write failing tests in `tests/roadmap/intake/test_roadmap_intake_timing.py` for six phase durations, `devops_cli_roadmap_step_seconds` samples under `intake`, `--timing-json` JSONL append, `intake-timing` Markdown table and medians, omitting `--timing-json`, unchanged writes, and help page link.
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_timing.py`
- [x] 1.2 Add intake `StepName` values in `src/devops_cli/roadmap/failure.py`, create `src/devops_cli/roadmap/intake/timing.py`, instrument `src/devops_cli/roadmap/intake/intake.py`, add `--timing-json` and `intake-timing` commands in `src/devops_cli/commands/`, and pass all timing and existing tests.
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_timing.py tests/roadmap/intake/test_roadmap_intake_command.py tests/roadmap/test_roadmap_failure.py tests/telemetry/test_roadmap_intake_implement_metrics.py`

## 2. Documentation and quality gates (documents)

- [x] 2.1 Add `docs/roadmap/intake-timing.md`, update `HELP.roadmap` in `src/devops_cli/lang/en/help.py`, regenerate CLI docs with `uv run devops docs generate`, archive `4404-intake-timing-report`, and verify gates.
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck,test-tree`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
