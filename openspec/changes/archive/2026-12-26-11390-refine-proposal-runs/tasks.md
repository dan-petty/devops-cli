# Tasks

## 1. Settings and dead code

- [x] 1.1 Refuse a value above 1 for `stage` and `implement`, and delete `src/devops_cli/roadmap/branch_runs.py`
  - Verification: `$ uv run pytest -q tests/roadmap/test_branch_runs.py tests/config/test_every_setting_has_a_reader.py`

## 2. Proposal runs

- [x] 2.1 Run the drafts at the same time, each with its own context, tally and client
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_phase_runs.py`
- [x] 2.2 Check each draft in `read`, compare in `judge` and write one result in `publish`
  - Verification: `$ uv run pytest -q tests/roadmap/refine/test_roadmap_refine_proposal_runs.py tests/roadmap/refine/test_roadmap_refine_phases.py`
- [x] 2.3 Hold the slots of the lane times the runs at 2
  - Verification: `$ uv run pytest -q tests/k8s/test_roadmap_refine_template.py tests/roadmap/test_roadmap_refine_pod.py`

## 3. Report

- [x] 3.1 Add `--by branch_runs` to `devops roadmap eval grades`
  - Verification: `$ uv run pytest -q tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`

## 4. Documents

- [x] 4.1 Describe the runs in `docs/roadmap/refine.md`, `docs/roadmap/job-success.md`, `docs/ROADMAP_WORKFLOW.md`, `CONTEXT.md` and the history of ADR 0049, and correct the reason of the stage layout in `docs/CLUSTER.md` and `k8s/devops/workflowtemplate-stage.yaml`
  - Verification: `$ uv run devops docs check`
