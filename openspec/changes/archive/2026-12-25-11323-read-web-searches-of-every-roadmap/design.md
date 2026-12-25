# Design

## Context

The alert group `roadmap-service-activity` in `k8s/devops/monitoring/prometheus-rules-values.yaml` watches the Service's GitHub writes, the deliveries of its own writes and its web searches. The web search counter `devops_cli_web_searches_total` is sent by the Service job `roadmap-service` and by the row jobs, including `roadmap-alternatives` and `roadmap-refine`. The current rules select only the old job labels (`k8s/devops/monitoring/prometheus-rules-values.yaml:499-501` and `:521-523`). See `proposal.md` for the motivation.

## Goals / Non-Goals

**Goals:**

- Both web search alert rules count searches of the job `roadmap-service` and each `roadmap-` Job.
- The promtool cases in the existing fixtures prove the behavior of both rules.

**Non-Goals:**

- Change the severity, the wait, the annotations or the other alert rules of the group.
- Add a recording rule or change the telemetry labels.

## Decisions

### Use `job=~"roadmap-service|roadmap-.+"` in both rules

The repository already uses this matcher for the recording rules and for `RoadmapPersonCauseInflowHigh` (`k8s/devops/monitoring/prometheus-rules-values.yaml:38`, `:43`, `:476`, `:834`). It matches the Service and each row job now and each row pod that k8s-monitoring names after a pod later. The comments at `k8s/devops/monitoring/prometheus-rules-values.yaml:23-24` state that k8s-monitoring names the job of a row pod after the pod.

### Put the 3-day cases in the hourly fixture

`tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml:15` sets `evaluation_interval: 1h`, while `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml:17` sets `evaluation_interval: 1m`. `tests/prometheus/test_k8s_monitoring_alerting.py:280` sets `MAX_PROMTOOL_ROUNDS = 1_000`, and `:850-865` fails a case whose last `eval_time` over the interval passes that limit. A 150-hour case at 1m makes 9,000 rounds; at 1h it makes 150. The 1-hour refused case fits in the 1-minute fixture because it ends at 40 minutes.

## Rejected alternatives

- **List the four job names `roadmap-service`, `roadmap-stage`, `roadmap-alternatives` and `roadmap-refine`.** A new row that gets its own pod Job gets a new `roadmap-<row>` label and makes the list wrong again. The issue body rejects this alternative. The recording rules at `k8s/devops/monitoring/prometheus-rules-values.yaml:38` use the regex for the same reason.
- **Use no job matcher.** A search from a person at a workstation has `job="devops-cli"` and would hide a check that stopped. The existing case "A search of another job does not count" in `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml:108-121` asserts that this series does not suppress the alert.

## Risks / Trade-offs

- A job outside `roadmap-service` and `roadmap-.+` does not count. Row pods follow the `roadmap-<row>` naming (`k8s/devops/monitoring/prometheus-rules-values.yaml:23-24`), so a new row counts without a rule edit.
- A future job whose name starts with `roadmap-` and sends a search counts as a roadmap search. The Service and its row jobs own the search providers, so this matches the intent of the issue.

## Open Questions

None.
