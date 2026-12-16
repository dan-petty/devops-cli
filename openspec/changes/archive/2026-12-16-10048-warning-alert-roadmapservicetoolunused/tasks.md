# Tasks

## 1. The unused-tool rule sums over the rows (behavior)

- [x] 1.1 In `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, add the cases of a tool that one row calls and another does not, of a tool that no row calls, of a call of an alternatives Job beside a Service series with no call, and of a tool that no alternatives Job calls. Remove the `row` label from each expected `RoadmapServiceToolUnused` alert. See the test fail.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, replace the expression, the description and the comment of `RoadmapServiceToolUnused` as `design.md` gives them. See the test pass.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. The documents (documents)

- [x] 2.1 Update the `RoadmapServiceToolUnused` row of the Alerting tables of `docs/CLUSTER.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that carries this change is live, run `uv run devops prometheus query 'ALERTS{alertname="RoadmapServiceToolUnused"}' --json` and post the result in one comment on #10048.
- Pending a person: mark the pull request ready and merge it.
