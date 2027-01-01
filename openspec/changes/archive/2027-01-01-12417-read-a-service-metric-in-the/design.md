# Design

## The query

`live_checks` in `src/devops_cli/roadmap/release_check.py` builds the query of each check from the
release tag. The check "Metrics of the new version" becomes:

```text
count(
  last_over_time(devops_cli_service_budget_limit_requests{job="roadmap-service"}[15m])
  * on (namespace, pod, container) group_left ()
  max by (namespace, pod, container) (last_over_time(kube_pod_container_info{namespace="devops", image_spec=~".+:<tag>(@.+)?"}[15m]))
)
```

The parts come from the function as it is now:

- `pinned` (`src/devops_cli/roadmap/release_check.py:160`) is the `image_spec` match of the release
  tag, and it is the same match of the check "Images of the release" and of the check "Restarts".
  The metric name is `CONST_SERVICE_METRIC_BUDGET_LIMIT`
  (`src/devops_cli/config/constants.py:2039`).
- `settled` (`src/devops_cli/roadmap/release_check.py:159`) is the `[15m]` window of the last half
  of the 30 minutes, so a series of a pod of the release before does not count.
- `_NAMESPACE` is `namespace="devops"`.
- Each side is a range vector of `settled`, so each side reads `last_over_time` before the
  aggregation and the join: `max by (...)` takes an instant vector, and a range selector inside an
  aggregation is an error of the query.
- `group_left ()` is the form of the join of the check "Restarts"
  (`src/devops_cli/roadmap/release_check.py:176-180`): the left side is the metric of the Service,
  the right side is the pod of the release. The right side is aggregated with
  `max by (namespace, pod, container)` because several `kube_pod_container_info` series can share
  one pod, and a one-to-many join would make the count wrong.
- The judge stays `_at_least(1, ...)`: one pod of the release that sends the metric passes, and an
  empty answer, or a series that holds no number, gives `no_data` through `outcome_of`
  (`src/devops_cli/roadmap/release_check.py:234-241`).

The query reads a gauge that the Service sets once at its start
(`src/devops_cli/roadmap/shared_state.py:272`), so `last_over_time` finds it in the window while the
pod runs, and no later delivery of the value is needed. The series name is in
`SERVICE_SERIES_NAMES` (`src/devops_cli/telemetry/instruments.py:1849`), so `sent_series()` holds
it and the registry test reads it.

## Tests

- `tests/roadmap/test_release_check.py` gets a test that reads the metric name out of the query of
  the check and asserts that `sent_series()` of `devops_cli.telemetry.instruments` holds it. This
  is the fault that the old query had: `target_info` is not in the set of names that the Service
  sends. The test fails for a name that the registry does not hold.
- The same file gets a test that builds the query for a release and asserts the `image_spec` match
  of the tag, the `namespace`, `pod` and `container` join, the `last_over_time` under `max by` of
  the pod side, and no `service_version`.
- The fake `_Cluster` of `tests/commands/test_roadmap_step_release_check.py:170` keys its empty
  answer on the new metric name, so the `no_data` case of the step still answers an empty vector.
  `_healthy` at `tests/commands/test_roadmap_step_release_check.py:98` needs no change: it returns
  the value `1` for a query that holds no `restarts_total` and no `detected_level`.

## Document

`docs/CLUSTER.md`, the table of the live check of a release, names `target_info` in the row
"Metrics of the new version". The row states that the check reads
`devops_cli_service_budget_limit_requests` of the Service and takes the release from `image_spec`
of `kube_pod_container_info`. The proof of a document is `uv run devops docs check`.

## Rejected alternatives

- **Keep `target_info` and add the label `service_version` to it.** Rejected:
  `openspec/specs/command-telemetry/spec.md:625` states that the metric Resource SHALL NOT hold
  `service.version`. The issue also asks for no new metric and no version label.
- **Read `devops_cli_command_total{version="<tag>"}`, the counter that carries the release.**
  Rejected: the label `version` is on `devops_cli_command_total`
  (`openspec/specs/command-telemetry/spec.md:623-628`), and the counter is emitted by the CLI
  entry (`src/devops_cli/main.py:225`), so the Service pod sends one point for the command that
  started it and no point for each later round. A series of one point 30 minutes before says
  nothing of the release now. `image_spec` of `kube_pod_container_info` says which pod runs the
  release, and the gauge of the Service says that the pod sends a metric.
- **Match the release on the time the metric started, with no pod join.** Rejected: a pod of the
  release before can still run and send the gauge for 15 minutes, so the count would pass a release
  whose own pods send no metric. The join is the form of the check "Restarts" in the same function.

## Open questions

None.
