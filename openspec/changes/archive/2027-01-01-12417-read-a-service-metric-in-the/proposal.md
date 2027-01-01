# Proposal

## Why

The check "Metrics of the new version" of the live check of a release (#12417) reads
`target_info{job="roadmap-service", service_version="<version>"}`. The Service sends no such series,
so the check gives `no_data` for each release, and the step, which passes a release only when each
check passes, opens one issue for each release, also for a good one (12 runs `failed`, 24 runs
`no_data`, 0 runs `passed` from 2026-12-31 to 2027-01-01, as the issue records). The check cannot
find the fault of a release until it reads a series that exists.

## What Changes

- The query of the check "Metrics of the new version" reads
  `devops_cli_service_budget_limit_requests{job="roadmap-service"}`, the gauge that the Service
  sends on its `/metrics` route, and takes the release from `image_spec` of
  `kube_pod_container_info` with a join on `namespace`, `pod` and `container`, the form of the check
  "Restarts" of the same function.
- The tests of `tests/roadmap/test_release_check.py` take a metric name of the Service registry and
  fail for a name that the registry does not hold, such as `target_info`. The fake of
  `tests/commands/test_roadmap_step_release_check.py` keys its empty answer on the new metric name.
- `docs/CLUSTER.md` names the series and the join in the table row of the check.

No new metric and no version label: `openspec/specs/command-telemetry/spec.md` keeps
`service.version` out of the metric Resource, and the Service sends no version on a metric.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-release-check`: the query of the check "Metrics of the new version" reads a metric of the
  Service and takes the release from the container image of the pod, and its answer is `no_data`
  when it holds no series.

## Impact

- `src/devops_cli/roadmap/release_check.py`: `live_checks`, the check "Metrics of the new version".
- `tests/roadmap/test_release_check.py` and `tests/commands/test_roadmap_step_release_check.py`.
- `docs/CLUSTER.md`, the table of the live check of a release.

The change fits one pull request.

## Feasibility

The premise was confirmed against the code, the spec and the metrics registry of the tree:

- `src/devops_cli/roadmap/release_check.py:193` queries
  `target_info{job="roadmap-service", service_version="<version>"}`.
- The Service `/metrics` route of `src/devops_cli/server/service.py:659` serves
  `generate_latest(GLOBAL_METRICS.registry)`. The set of names that the Service sends is
  `sent_series()` in `src/devops_cli/telemetry/instruments.py:1861`, which holds 170 names in this
  tree (a count from `uv run python -c "from devops_cli.telemetry.instruments import sent_series; print(len(sent_series()))"`),
  and it does not hold `target_info`.
- `devops_cli_service_budget_limit_requests` is in `SERVICE_SERIES_NAMES`
  (`src/devops_cli/telemetry/instruments.py:1849`, `src/devops_cli/config/constants.py:2039`) and the
  Service sets it in `src/devops_cli/roadmap/shared_state.py:272`, so it is a series that the Service
  sends on `/metrics` under `job="roadmap-service"` (`docs/CLUSTER.md:55`).
- `openspec/specs/command-telemetry/spec.md:625` forbids `service.version` on the metric Resource.
- The join `kube_pod_container_info` on `namespace`, `pod`, `container` is the form of the check
  "Restarts" at `src/devops_cli/roadmap/release_check.py:161,176-180`.

The live series and the value of the query were read by the issue author in Prometheus on
2027-01-01 (2 pods for v0.461.14, no result for v0.461.11). The plan changes only the query text,
the tests and a document, so the work runs offline; the result of the check on a live release is a
read that follows the merge, as the last task says.

**Premise verdict:** holds

## Existing Tool Considered

Prometheus with kube-state-metrics, both in use in the cluster and both Apache-2.0 and maintained
(the alternatives check in the issue body gives verdict `covers`). Prometheus evaluates the query of
the check, and kube-state-metrics exposes `kube_pod_container_info` with `image_spec`. The change
builds no tool and adds no metric; it corrects the query of a check that already exists.

The change deletes no internal code: the check, the fake and the table row stay, with a different
metric name and a different release label.
