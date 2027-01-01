# Tasks

## 1. Read a Service metric in the check

Kind: behavior. Reads: `src/devops_cli/roadmap/release_check.py`,
`src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_release_check.py`,
`tests/commands/test_roadmap_step_release_check.py`. Changes:
`tests/roadmap/test_release_check.py`, `tests/commands/test_roadmap_step_release_check.py`,
`src/devops_cli/roadmap/release_check.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/test_release_check.py`. Add a test
  `test_the_metrics_check_reads_a_service_metric` that takes the check "Metrics of the new version"
  from `live_checks`, reads the metric name from its `query` with a regular expression over
  `\bdevops_cli_[a-z0-9_]+\b`, and asserts that `sent_series()` of
  `devops_cli.telemetry.instruments` holds it. Add a test
  `test_the_metrics_check_matches_the_image_spec_of_the_release` that builds the same check for
  `_RELEASE` and asserts that its `query` holds
  `image_spec=~".+:v1.2.3(@.+)?"`, the join `on (namespace, pod, container) group_left ()` with
  `kube_pod_container_info`, the pod side `max by (namespace, pod, container) (last_over_time(kube_pod_container_info`
  so the aggregation takes an instant vector and not a range vector, and no `service_version`. In
  `tests/commands/test_roadmap_step_release_check.py:170`, change the key of `cluster.values` in
  `test_a_missing_metric_is_no_data_and_opens_the_issue` from `target_info` to
  `CONST_SERVICE_METRIC_BUDGET_LIMIT`, imported from `devops_cli.config.constants`, so the fake
  still answers an empty vector for the query that the check now sends. On the base, the two new
  tests of `tests/roadmap/test_release_check.py` fail: the query names `target_info`, which
  `sent_series()` does not hold, and it has no `image_spec` match.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_release_check.py tests/commands/test_roadmap_step_release_check.py` (fails before 1.2, passes after)
- [ ] 1.2 Change the query of the check "Metrics of the new version" in `live_checks` of
  `src/devops_cli/roadmap/release_check.py` to the text in `design.md`: count the pods of the
  release that send `CONST_SERVICE_METRIC_BUDGET_LIMIT` under `job="roadmap-service"`, with
  `last_over_time(...{settled})` on the metric and on
  `max by (namespace, pod, container) (last_over_time(kube_pod_container_info{{{_NAMESPACE}, {pinned}}}{settled}))`,
  joined with `* on (namespace, pod, container) group_left ()`. Import
  `CONST_SERVICE_METRIC_BUDGET_LIMIT` from `devops_cli.config.constants`. Keep the name of the check
  and the judge `_at_least(1, texts.release_check_metrics_detail)`, so an empty answer still gives
  `no_data` through `outcome_of`. Add no metric, no version label and no new constant.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_release_check.py tests/commands/test_roadmap_step_release_check.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/release_check.py tests/roadmap/test_release_check.py tests/commands/test_roadmap_step_release_check.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/release_check.py`

## 2. Document what the check reads

Kind: documents. Reads: `docs/CLUSTER.md`, `src/devops_cli/roadmap/release_check.py`. Changes:
`docs/CLUSTER.md`.

- [ ] 2.1 Change the row "Metrics of the new version" of the table in the section "Live check of a
  release" of `docs/CLUSTER.md` (`docs/CLUSTER.md:368`). Replace the sentence that names
  `target_info` with the behavior: the check reads
  `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of a pod of the release, and
  takes the release from `image_spec` of `kube_pod_container_info` through a join on `namespace`,
  `pod` and `container`. Write the prose in ASD-STE100.
  - Verification: `$ ! git grep -n "target_info" docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12417-read-a-service-metric-in-the` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and the first run of CronJob `roadmap-release-check` for that release has finished, read one run of the CronJob, run `kubectl -n devops create job --from=cronjob/roadmap-release-check release-check-manual` and then `kubectl -n devops logs job/release-check-manual`, and post the line of the check "Metrics of the new version" in one comment on #12417. That comment holds the line `<!-- devops-roadmap-agent-result -->`. The line must say `passed`. When the line says `no_data`, post the line of the run as it is: the query reads no series of the new release.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
