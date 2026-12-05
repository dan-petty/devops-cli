# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `RoadmapStore.job_comment`, registry enum, readers, and AST invariants
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_architectural_invariants.py tests/roadmap/stores/test_job_comment_writer.py`
- [x] 1.2 Implement `CommentJob` registry, `RoadmapStore.job_comment`, reader updates, and migrate all call sites in `src/devops_cli/`
  - Verification: `$ uv run pytest tests/invariants/test_architectural_invariants.py tests/roadmap/stores/ tests/roadmap/steps/ tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_retitle.py tests/roadmap/test_roadmap_repair.py tests/roadmap/test_roadmap_stop_clear.py -q`

## 2. Quality Gates

- [x] 2.1 Archive OpenSpec change and pass `make lint` and `uv run devops docs check`
  - Verification: `$ make lint && uv run devops docs check`
