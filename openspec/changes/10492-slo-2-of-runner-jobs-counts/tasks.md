# Tasks

## 1. Behavior: SLO 2 counts each runner Job kind

- [ ] 1.1 Add to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` a firing
  case for a slow Job of each counted kind (`devops-cli-implement-*`, `devops-cli-runner-*`,
  `devops-cli-fix-checks-*`, `devops-cli-fix-conflict-*`, `devops-cli-docs-audit-*`,
  `devops-cli-infra-plan-*`, `devops-cli-infra-apply-*` and `review-<pull>-<head>`), and a case
  with a failed Job whose
  `kube_job_status_completion_time` is 0 beside one slow completed Job; the new-kind cases fail on
  the base commit
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
- [ ] 1.2 Change the `job_name` pattern of `error_query` and `total_query` in
  `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` to
  `(devops-cli-(implement|runner|fix-checks|fix-conflict|docs-audit|infra-plan|infra-apply)-.+|review-[0-9]+-[0-9a-f]+)`
  and render the rules
  - Verification: `$ uv run python -m devops_cli.prometheus.slo_render --write`
- [ ] 1.3 Run the promtool suite over the rendered rules
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`

## 2. Behavior: the project review SLO 2 fact counts the same Jobs

- [ ] 2.1 Add `tests/roadmap/project_review/test_review_catalog.py::test_the_runner_jobs_slo2_fact_counts_a_review_job_and_leaves_out_a_failed_job`
  with promtool cases for a slow `review-<pull>-<head>` Job and a fast `devops-cli-fix-checks-*`
  Job (value 0.5), and for only a failed `devops-cli-implement-*` Job whose
  `kube_job_status_completion_time` is 0 (no series), and see it fail
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py -k runner_jobs_slo2`
- [ ] 2.2 Change the pattern of `prometheus.runner_jobs_slo2` in
  `src/devops_cli/roadmap/project_review/catalog.yaml` to the same pattern, filter both counts on
  `max_over_time(kube_job_status_completion_time[...]) > 0`, and change the definition text to
  name the counted rows and the review Jobs and to state that a failed Job does not count
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py -k runner_jobs_slo2`

## 3. Documents: SLO 2 text and README

- [ ] 3.1 Update the description and the header comment of
  `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` to name the counted runner Job rows and
  the review Jobs and to state that a failed Job does not count, and keep the statement that a
  window with no completed runner Job reads an error ratio of 0
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`
- [ ] 3.2 Update the SLO 2 row and the sentence under the Service levels table of `k8s/README.md`
  to name the counted rows and the review Jobs and to state that a failed Job does not count, keep
  the denominator-one and zero-ratio statement, and change the `RunnerJobsDuration` page row so
  its `Do this` reads the runner Jobs of each counted kind with
  `kubectl -n devops get jobs -l app.kubernetes.io/name=devops-cli-job` instead of only
  `component=roadmap-implement`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The two queries in `k8s/monitoring/dashboards/services.toml` of dan-petty/homelab change after
  the release in dan-petty/homelab#1736; that repository holds the copy.
- Pending an agent: after the release, replace `{{.window}}` with `7d` in the `total_query` of
  `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, run
  `uv run devops prometheus query '<total_query>'`, and post the returned value in one comment on
  the item. A value of 1 or more confirms that SLO 2 counts a runner Job that ended in the last 7
  days.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
