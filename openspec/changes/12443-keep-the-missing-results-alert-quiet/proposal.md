# Proposal

## Why

The alert `RoadmapJobResultsMissing` fires when the roadmap Service is idle, because its
expression reads the result series alone and never asks whether a job ran (#12443). Of the four
fires in the 16 days before 2027-01-02, two had fewer than 5 runs that ended in the last 3 hours
and reported no lost result, and each fire made an incident issue and used jobs of the Service.
The alert must fire only when runs ended in the last 3 hours and no result sample arrived.

## What Changes

- Add the ended-run condition to the expression of `RoadmapJobResultsMissing` in group
  `roadmap-job-grades` of `k8s/devops/monitoring/prometheus-rules-values.yaml`: the alert also
  needs at least 5 runs of the WorkflowTemplates `roadmap-alternatives`, `roadmap-implement`,
  `roadmap-refine` and `roadmap-stage` that ended in the phase `Succeeded`, `Failed` or `Error`
  in the last 3 hours, counted by `argo_workflows_workflowtemplate_triggered_total` of namespace
  `devops`. The limit of 5 is the limit of `RoadmapJobBroken`, because one run with no result
  line is normal.
- Add the hold time `for: 15m` to that alert, so the first runs after an idle time do not start
  it before their result sample arrives.
- Rewrite the summary and description of the alert to name the ended-run condition, the four
  templates and the hold time.
- Add the promtool cases to `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`:
  5 or more ended runs and no result sample in 3 hours fires; no ended run in 3 hours is quiet;
  only `roadmap-sweep` runs end and the alert is quiet. Update the expected annotations of the
  existing `RoadmapJobResultsMissing` case to the new text.
- Change the row of `RoadmapJobResultsMissing` in `k8s/README.md` and in `docs/CLUSTER.md`,
  including its `For` column.
- Change the requirement `Job grade alerting rules and promtool cases` in
  `openspec/specs/prometheus-job-grades/spec.md` through the delta of this change.

The change adds no metric, no recording rule, no command, no option and no code under `src/`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `prometheus-job-grades`: the alerting rule `RoadmapJobResultsMissing` and the promtool cases
  that prove its firing and quiet conditions.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`, group `roadmap-job-grades`.
- `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`.
- `k8s/README.md`, `docs/CLUSTER.md`.
- `openspec/specs/prometheus-job-grades/spec.md` (written by the archive of this change).

## Feasibility

The premise was confirmed against the repository and the tools of the plan run:

- The rule of today at `k8s/devops/monitoring/prometheus-rules-values.yaml:1443` holds the two
  branches on `devops_cli:job_attempts:count1m` and `up{job="roadmap-service"}` only, with
  `for: 0m` at line 1452 and no series of a run. Nothing in its expression can tell an idle
  Service from a lost result (`sed -n 1443,1460p k8s/devops/monitoring/prometheus-rules-values.yaml`).
- The series that the new condition reads is already served and already read by the rule group
  `argo-workflows` of the same values file, at
  `k8s/devops/monitoring/prometheus-rules-values.yaml:902`, and its label set
  (`name`, `phase`, `exported_namespace`) is the label set of
  `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:17`. `argo_workflows_workflowtemplate_triggered_total`
  is in `SERVED_SERIES` of `tests/prometheus/test_k8s_monitoring_alerting.py`, so the check
  `test_each_product_rule_expression_names_only_served_series` accepts the expression.
- The fixture and its rule file work offline: `promtool, version 3.17.0` is on `PATH` of the
  plan run, and `uv run pytest -q tests/prometheus/test_k8s_monitoring_alerting.py` passed with
  99 tests on the tree of the plan.
- The four templates exist in the cluster manifests:
  `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`,
  `k8s/devops/workflowtemplate-roadmap-implement.yaml`,
  `k8s/devops/workflowtemplate-roadmap-refine.yaml` and
  `k8s/devops/workflowtemplate-stage.yaml` carry the WorkflowTemplate names `roadmap-alternatives`,
  `roadmap-implement`, `roadmap-refine` and `roadmap-stage`.

**Premise verdict:** holds

Related work: #5919 (closed; archived as `2026-12-08-5919-job-grade-gauges-alerts`) created the
alert and the group, and this change corrects its firing condition.

The change fits one pull request.

## Existing Tool Considered

Prometheus alerting rules and the promtool unit test runner that the repository already uses
cover the need, with the counter `argo_workflows_workflowtemplate_triggered_total` that the
Argo Workflows controller already exports and Prometheus already scrapes. The change adds no
tool, no library, no metric and no recording rule. It deletes no internal code.
