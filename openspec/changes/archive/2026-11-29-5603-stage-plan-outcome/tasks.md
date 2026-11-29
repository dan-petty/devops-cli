# Tasks

## 1. Stage Line and Plan Outcomes

- [x] 1.1 Write failing tests for `plan=<n>` on staged lines, `stage_plan_query`, `plan_outcome`, `plan_funnel`, JSON `plan_outcome`, and text report rendering
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/roadmap/test_plan_outcome.py tests/roadmap/stage/test_roadmap_stage_job_entry.py`
- [x] 1.2 Add `plan=<n>` emission in `src/devops_cli/roadmap/stage/stage.py`, implement `src/devops_cli/roadmap/plan_outcome.py`, and integrate `plan_outcome` into `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/lang/en/messages.py`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/roadmap/test_plan_outcome.py tests/roadmap/test_job_grade_report.py tests/roadmap/test_judge_verdict.py tests/roadmap/stage/test_roadmap_stage_job_entry.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md` for `plan=<n>` and `plan_outcome`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`
