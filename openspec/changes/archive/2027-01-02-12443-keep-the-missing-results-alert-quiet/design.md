# Design

## Context

See `proposal.md` for the motivation. The rule group `roadmap-job-grades` of
`k8s/devops/monitoring/prometheus-rules-values.yaml` holds one alerting rule per condition on the
1-minute result series `devops_cli:job_attempts:count1m` that the Loki ruler writes to Prometheus.
`RoadmapJobResultsMissing` (line 1443) reads two branches of that series and the gauge
`up{job="roadmap-service"}`. Its promtool unit tests are the cases of
`tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`, which `uv run pytest
tests/prometheus/test_k8s_monitoring_alerting.py` runs with `promtool test rules`.

The controller already counts the runs of each WorkflowTemplate in
`argo_workflows_workflowtemplate_triggered_total`, and the rule group `argo-workflows` of the same
values file reads that counter at `k8s/devops/monitoring/prometheus-rules-values.yaml:902`.

## Goals / Non-Goals

**Goals:**

- The alert fires only when the runs of the templates that write a result line ended in the last
  3 hours and no result sample arrived.
- The three promtool cases of the issue fail on the rule of today and pass on the rule of this
  change.
- One row per document and one requirement of the spec name the new condition and the hold time.

**Non-Goals:**

- No change of the recording rules, of the Loki ruler rules, or of the Service.
- No change of any other alert of the group, including `RoadmapJobBroken`.
- No silence, no inhibition rule and no dashboard row.

## Decisions

- **Count the ended runs of the four templates that write a result line.** The expression adds
  `sum(increase(argo_workflows_workflowtemplate_triggered_total{exported_namespace="devops",name=~"roadmap-(alternatives|implement|refine|stage)",phase=~"Succeeded|Failed|Error"}[3h])) >= 5`.
  `roadmap-sweep`, `roadmap-metrics` and `roadmap-intake` run with no result line, so a run of
  them must not excuse a missing sample. The set holds the 4 templates that the issue names, of
  the 15 WorkflowTemplates whose name starts with `roadmap-`
  (`grep -rh "^  name: roadmap-" k8s/devops/workflowtemplate-*.yaml | sort -u`).
- **A limit of 5 runs.** One run with no result line is normal, for example a run that the
  Service stopped before the job wrote a result. The limit is the limit of `RoadmapJobBroken`,
  which reads `devops_cli:job_attempts:sum6h >= 5` at
  `k8s/devops/monitoring/prometheus-rules-values.yaml:1423`.
- **`for: 15m`.** The alert holds for 15 minutes, so a result sample that arrives some minutes
  after the first run of a busy period clears the condition before the alert fires. The promise
  in `promtool test rules` is a lookup at an evaluation time that is at least 15 minutes after
  the condition first holds.
- **Keep the label `exported_namespace="devops"`.** The scrape of the controller renames the
  label `namespace` of the counter to `exported_namespace`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:892`), so `namespace` would select nothing
  and the condition would never hold. The label set of a sample is the label set of
  `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:17`.
- **The new promtool cases use `evaluation_interval: 1h` and an `eval_time` under 1000
  evaluations**, as the header of `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`
  requires for the budget check `test_no_promtool_case_evaluates_more_rounds_than_the_budget`.
  The three cases each feed the counter with a burst of 5 runs in 3 hours, with no burst, and
  with a burst of `roadmap-sweep` runs, and one `devops_cli:job_attempts:count1m` sample more
  than 3 hours and less than 7 days before the evaluation.

## Rejected alternatives

- **Use the Workflow count from the Job series of the runner pods.** The rule would then need
  the label set of the Job that the controller creates for each run, and the issue reports that
  Prometheus already has `argo_workflows_workflowtemplate_triggered_total`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:902` and
  `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:17`).
- **Keep `for: 0m` and raise the run limit instead.** A hold time is what covers the minutes
  between the end of a run and its result sample, and the limit of 5 already comes from
  `RoadmapJobBroken` at `k8s/devops/monitoring/prometheus-rules-values.yaml:1423`; the issue
  asks for both.
- **Add a recording rule for the run count.** One alert reads that series, so a recording rule
  would add a name that no other reader needs; the issue records that the change adds no
  recording rule.

## Risks / Trade-offs

- **The counter is not served for a WorkflowTemplate that never ran.** `increase` then yields no
  series and the condition is absent, so the alert stays quiet for a Service that never ran a
  job. This is the wanted state: a Service that never ran a job lost no result.
- **An alert that a test keeps quiet for the wrong reason.** A case with no counter series reads
  quiet, so each firing case supplies the counter series of the four templates, and the case of
  `roadmap-sweep` alone supplies a counter series of a template outside the four. The test that
  fails on the rule of today is the idle case: the rule of today reports it active.
- **The round budget.** A case that evaluates past 1000 rounds fails
  `test_no_promtool_case_evaluates_more_rounds_than_the_budget`; the 1-hour interval keeps the
  cases under it.
