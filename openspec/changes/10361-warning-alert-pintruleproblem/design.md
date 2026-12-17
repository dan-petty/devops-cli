# Design: the pint series problem of rule slo:sli_error:ratio_rate5m

## Context

#10361 reports the warning alert `PintRuleProblem` for rule `slo:sli_error:ratio_rate5m` of `devops_cli_alerting_rules.yml` with the check `promql/series`. The alert names the rule and the file, and no group, and the file holds 4 rules of that name (`k8s/devops/monitoring/prometheus-rules-values.yaml:1411`, `:1588`, `:1765`, `:1942`). The issue body records no label of the `pint_problem` series, Alertmanager reports the alert as not firing, and this checkout reads no Prometheus, so the group that pint blamed live is unknown.

pint 0.90.0 reports `promql/series` at severity `Bug` for a selector with no series at now (`didn't have any series for the ... metric in the last 1w`, or `doesn't currently have the ... metric`), and reports nothing for a selector that a fallback `or vector(...)` covers. The `PintRuleProblem` alert fires for `bug` and `fatal` only.

One of the 4 rules got the fallback in #10049 (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:33-35`): its total query ends in `or vector(1)` and its error query in `or vector(0)`. The 3 other specs hold no fallback on the selectors of their SLI: `k8s/devops/monitoring/slos/llm-gateway-latency.yaml:19-22`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml:15-16` (its error query has `or vector(0)` and its total query has none) and `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml:18-19`.

## Goals / Non-Goals

Goals:
- The `slo:sli_error:ratio_rate5m` recording of the SLOs `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency` holds a sample at every evaluation, so pint reports no `promql/series` problem at severity `bug` or `fatal` for the rule name.
- The SLO 1, SLO 3 and SLO 4 rows of `k8s/README.md` and the sentence under the Service levels table state what an empty window reads.

Non-Goals:
- The `runner-jobs-duration` SLO: #10049 gave it the fallback and #10346 merged it on 2026-12-16.
- The `PintRuleProblem` alert rule, its threshold, its annotation and the pint ignore list: they live in the environment tree of dan-petty/homelab, not in this checkout.
- The `promql/series` check of pint, and the emitters of the 3 series (`litellm` of the gateway, the roadmap Service): the change keeps both as they are.

## Decisions

### Give the 3 remaining SLO specs the zero branch of the SLI

Each of the 3 specs gets `or vector(0)` at the end of its error query and `or vector(1)` at the end of its total query, the shape that `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:33-35` holds since #10049. `sloth generate` writes each query inside its own parentheses (`k8s/devops/monitoring/prometheus-rules-values.yaml:1942-1947`), so the ratio of an empty window is `vector(0)` over `vector(1)`, which is the value 0 with the labels of the recording rule and no label of the source.

The branch on the total query alone does not do: `promtool test rules` on a render that holds only `or vector(1)` reports `got: nil` for `slo:sli_error:ratio_rate5m` of `llm-gateway-latency` with a case of no input series. Both sides carry a branch, as SLO 2 does.

### Fix the SLI and not the pint configuration

The recording rules keep their selectors and gain a sample, so pint's `promql/series` check finds a series at now for the rule and for the recordings that read it. An ignore entry would quiet the alert and leave the recording without a sample, so the burn-rate recordings and the alerts of the 3 SLOs would keep a missing series, and the entry would also cover the 3 other rules of the same name in the same file.

### Cover all 3 SLOs of the name

The alert names the rule and the file and no group, and the 4 rules of the name differ in their group only. A change to one group would leave 2 rules of the name open, so the change edits all 3 specs that still hold the defect.

### Keep the renderer and the classification of a Sloth page incident as they are

`SloSpec.grouping` reads the `by (...)` clause of the outer query of the total query. `outer_grouping_labels` of the 3 new total queries returns `frozenset({'repo', 'row'})` for `roadmap-service-rounds` and `frozenset()` for the 2 gateway SLOs, the value it returns today, so the event count of a Sloth page incident (`src/devops_cli/roadmap/incident.py:655`) and the labels of the dashboards do not change. The dashboards select the ratio with `repo=~"$repo"` (`k8s/devops/dashboards/roadmap-pipeline.json:125`), and a sample with no `repo` label does not match a matcher on a label that the sample lacks, so the empty-window sample of `roadmap-service-rounds` adds no row to a panel.

### State the zero ratio in the SLO text

The SLO 1, SLO 3 and SLO 4 rows of the Service levels table of `k8s/README.md:293-296` say what the denominator reads in an empty window, and the sentence under the table (`k8s/README.md:299`) states that a window with no event reads an error ratio of 0, as it does for SLO 2.

## Risks Trade-offs

- A window with no event reads a perfect window. `slo:sli_error:ratio_rate4w` is `sum_over_time(slo:sli_error:ratio_rate5m[4w]) / count_over_time(slo:sli_error:ratio_rate5m[4w])`, so each empty window adds 0 to the sum and 1 to the count, and the 28-day average rises. SLO 2 holds the same trade-off since #10049.
- A gateway that serves no request reads a perfect window for that time, so the 2 gateway SLOs show no burn while the gateway is idle or down. The promtool case of no input series holds no `LlmGatewayRequests` and no `LlmGatewayLatency` alert.
- The sample that `roadmap-service-rounds` records in an empty window carries no `repo` and no `row`, so a query that sums the ratio over the label set of the source sees one more series than before. `max_over_time(...)` of the alert rules keeps its value: the sample is 0.

## Migration Plan

The change edits the product base of `k8s/devops`. Application `prometheus` of the environment reads `k8s/devops/monitoring/prometheus-rules-values.yaml`, and the chart writes it to the ConfigMap `prometheus-server` under the key `devops_cli_alerting_rules.yml`, which the server mounts at `/etc/config` (`k8s/devops/monitoring/prometheus-rules-values.yaml:1-13`). After the merge, the sync of that Application deploys the rules and the server reloads them. The rollback is a revert of the merge commit: the specs and the rendered file return to the shape of today, and the recordings go back to having no sample in an empty window.

## Open Questions

- The annotation of the alert names the file `/etc/prometheus/devops_cli_alerting_rules.yml`, and the values file names `/etc/config/devops_cli_alerting_rules.yml` (`k8s/devops/monitoring/prometheus-rules-values.yaml:10-12`). The check of this change reads the key `devops_cli_alerting_rules.yml` of the ConfigMap `prometheus-server`, so neither path changes the plan. The annotation is in the environment tree, and this change leaves it.
- Which of the 4 groups pint blamed live stays unknown until the `pint_problem` series holds the problem again or the post-merge query runs. The change closes the 3 groups that can still give the problem for that name.

## Rejected Alternatives

- Add an ignore entry for the rule to the pint configuration. The environment watch configuration is not in this checkout (`openspec/changes/archive/2026-12-13-9153-give-5-product-metrics-a-series/proposal.md:47`), so the entry would be a change of dan-petty/homelab; the 4 rules of the name share the file, so one entry quiets all 4 SLOs; and the recording would still hold no sample in an empty window, so pint would go on reporting the burn-rate recordings and the alerts that read it. Rejected.
- Disable the `promql/series` check of pint or lower the severity of the alert. The check is the one that raised the alert, and the alert's description names the ignore entry as the last option after the rule and the exporter (issue #10361). Rejected.
- Give the branch to the total query alone. `promtool test rules` on a render of `llm-gateway-latency` with `or vector(1)` on the total query and no branch on the error query reports `got: nil` for `slo:sli_error:ratio_rate5m` with a case of no input series, so the recording would still hold no sample and pint would still report the selectors of the error query. Rejected.
- Use `or vector(0)` on the total query. The ratio of an empty window is then `0` over `0`, and the archive of #10049 records the value `NaN` of promtool 3.17.0 for that shape (`openspec/changes/archive/2026-12-16-10049-warning-alert-pintruleproblem/design.md:61`). Rejected.
- Give the branch to the 3 specs in one step for the 2 gateway SLOs and the roadmap SLO through a shared helper or a renderer option. The 3 specs hold the branch as text, as SLO 2 does, and a renderer option would add a field that 4 specs of the same shape do not need. Rejected.
- Add a promtool case that reads the live `pint_problem` series. `promql/series` needs a live Prometheus, so a promtool case cannot run the check; the case with no input series covers the recording, and the live query of the post-merge check covers pint. Rejected.
