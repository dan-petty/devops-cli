# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the severity of each command path, tool call and job row, and the handler
  - Verification: `$ uv run pytest tests/telemetry/test_run_severity.py tests/roadmap/test_roadmap_run_job_counts.py tests/roadmap/test_roadmap_tool_error_classes.py`
- [x] 1.2 Add `Severity`, the handler, the label on the three counters and the series pre-seeding
  - Verification: `$ uv run pytest tests/telemetry tests/roadmap/test_roadmap_run_job_counts.py`

## 2. Documents

- [x] 2.1 Instrument help text, `docs/TELEMETRY.md` and the spec delta of `command-telemetry`
  - Verification: `$ uv run devops openspec validate 10631-severity-label`
