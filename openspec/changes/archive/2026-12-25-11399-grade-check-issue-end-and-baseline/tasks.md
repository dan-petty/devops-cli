# Tasks

## 1. Each grade issue has one end

Kind: behavior. Changes: `src/devops_cli/roadmap/steps/grade_check.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`.

- [x] 1.1 Write `test_closed_grade_100_issue_ends_the_check_of_its_period` and `test_open_grade_issue_closes_once_when_the_held_grade_is_too_few`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_grade_check.py` (the tests fail on the base)
- [x] 1.2 Read the close time of the grade-100 issues, close at `too few`, and delete `stable_100_days`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ ! git grep -n stable_100 src/ tests/`

## 2. The efficiency signal reads the recorded medians

Kind: behavior. Changes: `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/roadmap/steps/grade_check.py`, `tests/roadmap/test_job_grade_report_history.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`.

- [x] 2.1 Write `test_grade_report_cold_start_ignores_a_mean_far_above_the_median` and `test_grade_check_logs_one_line_for_a_missing_baseline`, and give the test of the 25% rise a mean with no rise.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_job_grade_report_history.py tests/roadmap/steps/test_roadmap_step_grade_check.py` (the tests fail on the base)
- [x] 2.2 Compare the medians in `efficiency_exceeded`, log the missing baseline, and give the number of baselines in the JSON line.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_grade_report_history.py tests/roadmap/steps/test_roadmap_step_grade_check.py`

## 3. The Workflow gets the Prometheus address

Kind: other. Changes: `k8s/devops/workflowtemplate-grade-check.yaml`.

- [x] 3.1 Set `DEVOPS_CLI_PROMETHEUS_URL` in the container, as `k8s/devops/workflowtemplate-project-review.yaml` does.
  - Verification: `$ uv run pre-commit run argo-lint --all-files --hook-stage manual`
  - Verification: `$ uv run pre-commit run kubeconform --all-files --hook-stage manual`

## 4. The documents state the rules

Kind: other. Changes: `docs/roadmap/job-success.md`, `docs/CLUSTER.md`.

- [x] 4.1 Write the ends of a grade issue, the cold-start rule and the line for a missing baseline.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, read one scheduled run in Loki (`{namespace="devops"} |= "\"job\":\"grade_check\""`). `baselines` is above 0 for dan-petty/devops-cli, and each planned `perf` create has a 7-day median 25% or more above the 28-day median in Prometheus at the time of the run.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
