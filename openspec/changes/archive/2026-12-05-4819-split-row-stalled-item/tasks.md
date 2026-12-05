# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/split/test_roadmap_split.py` covering stall classifier, `under_cap` guard, `ci_infra` filtering, exact 1-to-1 criterion coverage + 1 repair + cycle check, checkpointed resume (`split.parts`), milestone comment-only handling, `--plan`/`--dry-run`/bounds, and `split` row due predicate
  - Verification: `$ uv run pytest -n 0 tests/roadmap/split/test_roadmap_split.py`
- [x] 1.2 Add `SplitRecordKey`, `src/devops_cli/roadmap/split/split.py`, `src/devops_cli/ai/tasks/roadmap_split.md`, `devops roadmap split` CLI command, and `split` row in `DEFAULT_DUE_TABLE`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/split/ tests/roadmap/test_roadmap_run_service.py tests/roadmap/test_roadmap_repair.py tests/telemetry/test_roadmap_row_seconds.py`

## 2. Documents and Quality Gate

- [x] 2.1 Update `docs/roadmap/jobs.md`, `docs/roadmap/package-layout.md`, `docs/TELEMETRY.md`, and run `uv run devops openspec archive 4819-split-row-stalled-item && make lint`
  - Verification: `$ uv run devops docs check && uv run devops openspec archive 4819-split-row-stalled-item && make lint`
