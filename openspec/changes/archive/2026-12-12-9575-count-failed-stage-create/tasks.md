# Tasks

## 1. A refused create writes its line

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_submit.py`, `tests/roadmap/stage/test_roadmap_stage_submit.py`. Changes: the same two files.

- [x] 1.1 Write the failing test `test_a_refused_create_writes_one_failed_line_with_a_class_that_is_no_infra_cut`: a create that gets HTTP 403 raises `ClusterJobError` and writes one `job=stage result=failed class=refused_tool infra=false` line with the unit name of the Job
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_submit.py`
- [x] 1.2 Call `log_job_result` in `_submit` before the error is raised again (design.md, Decisions 1 to 3)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_submit.py`

## 2. Documents

- [x] 2.1 Add the case to `docs/roadmap/job-success.md` and to the class `refused_tool` of `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
