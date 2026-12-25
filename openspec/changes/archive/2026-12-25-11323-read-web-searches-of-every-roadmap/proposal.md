# Proposal

## Why

Issue #11323 reports that two alert rules read `devops_cli_web_searches_total` with old job labels. `RoadmapServiceAlternativesNotSearching` selects only `job="roadmap-service"`, while the searches now run in the jobs `roadmap-alternatives` and `roadmap-refine`, so the alert fires while searches happen. `RoadmapServiceWebSearchRefused` selects only `roadmap-service` and `roadmap-stage`, so a 402 or 429 refusal in a row job starts no alert.

## What Changes

- Change the `job` matcher of `RoadmapServiceAlternativesNotSearching` and `RoadmapServiceWebSearchRefused` in `k8s/devops/monitoring/prometheus-rules-values.yaml` to `job=~"roadmap-service|roadmap-.+"`, the matcher that the recording rules and `RoadmapPersonCauseInflowHigh` already use.
- Update the comments above both rules to name the job `roadmap-service` and each `roadmap-` Job.
- Add promtool cases that show:
  - searches only in `roadmap-alternatives` do not fire `RoadmapServiceAlternativesNotSearching`;
  - searches only in `roadmap-refine` do not fire `RoadmapServiceAlternativesNotSearching`;
  - no search of a matching job in 3 days fires `RoadmapServiceAlternativesNotSearching`;
  - a 429 in `roadmap-refine` fires `RoadmapServiceWebSearchRefused`.
- Update the alert rows of `docs/CLUSTER.md` and `k8s/README.md` to say that both rules count the job `roadmap-service` and each `roadmap-` Job.

This change carries a spec delta because the alert rules are a manifest whose firing behavior is observable; the `roadmap-service-alerts` capability states that behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the activity group selectors, the refused web search alert and the alternatives search alert now count `devops_cli_web_searches_total` for the job `roadmap-service` and each `roadmap-` Job.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: two alert expressions and their comments.
- `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml` and `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`: promtool cases.
- `docs/CLUSTER.md` and `k8s/README.md`: the two alert rows.
- No new dependency and no deleted internal code. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise is confirmed against the repository on 2026-12-24. `k8s/devops/monitoring/prometheus-rules-values.yaml:499-501` selects `devops_cli_web_searches_total` with `job=~"roadmap-service|roadmap-stage"` and `result=~"402|429"`, and `:521-523` selects it with `job="roadmap-service"`. The WorkflowTemplates `roadmap-alternatives` and `roadmap-refine` exist at `k8s/devops/workflowtemplate-roadmap-alternatives.yaml:21` and `k8s/devops/workflowtemplate-roadmap-refine.yaml:19`. The matcher `job=~"roadmap-service|roadmap-.+"` already appears at `k8s/devops/monitoring/prometheus-rules-values.yaml:38`, `:43`, `:476` and `:834` (`RoadmapPersonCauseInflowHigh`). `uv run promtool --version` reports `promtool, version 3.17.0`.

## Existing Tool Considered

Prometheus `promtool` validates and unit-tests these rules, and `tests/prometheus/test_k8s_monitoring_alerting.py:817` already runs `promtool check rules` and `promtool test rules` over the product rules and their fixtures. The alternatives check of 2026-12-24 in #11323 records the verdict `none` and names no new tool. The change builds no code and deletes no code.
