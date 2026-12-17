# Proposal: #10361 the pint series problem of rule slo:sli_error:ratio_rate5m

## Why

#10361: the warning alert `PintRuleProblem` fired for rule `slo:sli_error:ratio_rate5m` of `/etc/prometheus/devops_cli_alerting_rules.yml` with the check `promql/series`. Four Sloth SLOs of `k8s/devops/monitoring/slos/` record a rule of that name. The change of #10049 gave a zero branch to one of them, `runner-jobs-duration`. The other three, `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency`, record no sample at an evaluation where their selectors have no series, so pint reports the rule at severity `bug` and the alert can fire again.

Cause: the `slo:sli_error:ratio_rate5m` recording rules of the SLOs `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency` divide and subtract selectors with no zero branch, so the recording has no sample at an evaluation where the gateway received no request or the roadmap Service counted no run with `result="error"` since its pod started, and pint reports `promql/series` at severity `bug` for the rule.

## What Changes

- Each of the three specs under `k8s/devops/monitoring/slos/` gives its error query the branch `or vector(0)` and its total query the branch `or vector(1)`, as the `runner-jobs-duration` spec holds since #10049. A window with no event then reads an error ratio of 0 and records a sample.
- `sloth generate` through `devops_cli.prometheus.slo_render` renders the groups of the three SLOs of `k8s/devops/monitoring/prometheus-rules-values.yaml` again: 21 ratio recordings gain a sample at every evaluation, and the burn-rate recordings and the alerts of the three SLOs read recorded series that now exist.
- Each of the three promtool case files of the SLOs gains a case with no input series that reads the `slo:sli_error:ratio_rate5m` and `slo:sli_error:ratio_rate4w` samples of the value 0 and no alert.
- The SLO 1, SLO 3 and SLO 4 rows of the Service levels table of `k8s/README.md` and the sentence under that table state that a window with no event reads an error ratio of 0.
- The change is observable, because a recording rule gains a sample at every evaluation of an empty window: it carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `product-monitoring-content`: the SLIs of `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency` return a sample of the value 0 in a window with no event, their recordings hold a sample at every evaluation, and the SLO 1, SLO 3 and SLO 4 rows of `k8s/README.md` say so.

## Impact

- Manifest: `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`, `k8s/devops/monitoring/slos/llm-gateway-latency.yaml`, and the three SLO groups of `k8s/devops/monitoring/prometheus-rules-values.yaml`, rendered by `sloth generate`.
- Tests: `tests/fixtures/prometheus_rules/slo_roadmap_service_rounds_tests.yaml`, `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml`, `tests/fixtures/prometheus_rules/slo_llm_gateway_latency_tests.yaml`.
- Documents: `k8s/README.md`, the SLO 1, SLO 3 and SLO 4 rows and the sentence under the Service levels table.
- No file under `src/`: the renderer, the spec loader and the classification of a Sloth page incident read the same fields and the same grouping labels.
- No new dependency, no new metric, no new alert, no new option. The `PintRuleProblem` alert rule, its threshold and the homelab pint configuration do not change.

## Feasibility

- `grep -n "record: slo:sli_error:ratio_rate5m" k8s/devops/monitoring/prometheus-rules-values.yaml` prints 4 lines, at `:1411`, `:1588`, `:1765` and `:1942`, in the groups `sloth-slo-sli-recordings-llm-gateway-latency`, `sloth-slo-sli-recordings-llm-gateway-requests`, `sloth-slo-sli-recordings-roadmap-service-rounds` and `sloth-slo-sli-recordings-runner-jobs-duration`. The alert names the rule and the file and no group, so the 4 rules share the name.
- The merged change of #10049 (pull request #10346, merged 2026-12-16 18:04 UTC, released in v0.372.3) added `or vector(1)` to the `total_query` of `runner-jobs-duration` (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:33-35`). The other 3 specs hold no `or vector(...)` on the selectors of their SLI: `k8s/devops/monitoring/slos/llm-gateway-latency.yaml:19-22`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml:15-16` (the error query only) and `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml:18-19`.
- pint 0.90.0 (`pint version` prints `0.90.0 (revision: ed2d8fafcee74d9dd23872adbfba5f9ce1efc506)`) against a local HTTP server that answers `/api/v1/query`, `/api/v1/query_range` and `/api/v1/metadata` with no series at now for the 6 selectors of the three SLIs reports 35 `promql/series` problems at severity `Bug` over the 51 rules of the three groups, the first of them on `slo:sli_error:ratio_rate5m`. With the branches in the 3 specs the same run reports no `promql/series` problem and no `Bug`.
- pint 0.90.0 reports a selector with no series at now as `Bug` (`didn't have any series for the ... metric in the last 1w`, or `doesn't currently have the ... metric`), and reports nothing for a selector that a fallback `or vector(...)` covers. That is the shape that the `runner-jobs-duration` spec holds since #10049. The probe gives pint its answers by hand, so it shows which problem pint reports for that shape of answer and not the state of the live Prometheus.
- promtool 3.17.0 (`promtool --version`) on the render of today, with a case of no input series, reports `got: nil` for the `slo:sli_error:ratio_rate5m` and `slo:sli_error:ratio_rate4w` samples of the 3 SLOs. With the branches it reports the value 0 for both, and the 3 case files of the SLOs still pass. A branch on the total query alone still reports `got: nil`.
- `sloth generate --default-slo-period 28d` (sloth v0.16.0) writes the branches inside the parentheses of each query, so the ratio of an empty window is `vector(0)` over `vector(1)` and no label is added. `SloSpec.grouping` stays `frozenset({'repo', 'row'})` for `roadmap-service-rounds` and `frozenset()` for the 2 gateway SLOs, so the event count of a Sloth page incident in `src/devops_cli/roadmap/incident.py:655` does not change.
- `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports 63 warnings and 38 information findings on the file of today, and the same 63 and 38 on the file that holds the branches.
- The live `pint_problem` label of the alert is unread: the issue records no label, Alertmanager reports the alert as not firing, and this checkout reads no Prometheus. The 3 rules that still hold the defect give the same `promql/series` problem for the same name, so the change closes the name for every SLO of the repository.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-16 in the issue body gives the verdict `none` and names no tool; see the alternatives block of the issue body for its reason. No open, maintained tool covers the need: the need is a zero branch in the PromQL of 3 Sloth specs of this repository, and the change edits those specs. It uses the tools that the repository already runs: `sloth generate` (v0.16.0) through `devops_cli.prometheus.slo_render`, `promtool test rules` (3.17.0) through `tests/prometheus/test_k8s_monitoring_alerting.py`, and pint 0.90.0, the linter that raised the alert and whose `promql/series` check reports the rule. The change builds no tool: the written cost is 0 tokens and no elapsed time. It deletes no internal code: the 3 specs keep their shape and gain 2 branches each, and the renderer keeps its 12 groups.

The change fits one pull request.
