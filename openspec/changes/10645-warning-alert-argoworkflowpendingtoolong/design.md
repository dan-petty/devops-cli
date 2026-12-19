# Design

## Context

The group `argo-workflows` holds `ArgoWorkflowPendingTooLong` with `expr: sum(argo_workflows_gauge{phase="Pending"}) > 0` and `for: 15m` (`k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`). The existing promtool case gives Pending 2 and Running 1 and expects the alert (`tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:66-85`). The controller serves the gauge for both phases (`tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml:476-478`). `branch-gate` holds mutex `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml:78-79`), and every WorkflowTemplate in devops has a positive `activeDeadlineSeconds` (`k8s/devops/admissionpolicy-workflowtemplate.yaml:20-21`). See `proposal.md` for the motivation.

## Goals / Non-Goals

**Goals:**

- Fire `ArgoWorkflowPendingTooLong` only when at least one Workflow is Pending and no Workflow is Running for 15 minutes.
- Treat a missing Running series and a zero Running count as no Running Workflow.
- State the no-Running condition in the annotation and the Alerting table.

**Non-Goals:**

- Change the 15-minute threshold, the warning severity, the alert name or the recording rule `devops_cli:roadmap_pending_work:sum`.
- Add an alert for a Workflow that stays Running past its deadline.
- Add a new metric or recording rule.

## Decisions

### Use `unless` over the two phase sums

Expression: `sum(argo_workflows_gauge{phase="Pending"}) > 0 unless sum(argo_workflows_gauge{phase="Running"}) > 0`.

Both sides carry the empty label set after `sum`, so `unless` matches the two series and drops the Pending series only when the Running sum is above 0. When no Workflow runs, the Running series is absent or its sum is 0, so the right side of the comparison `> 0` is empty, `unless` drops nothing, and the left series stays. A local `promtool` 3.17.0 `promtool test rules` probe of this expression passed four cases: Pending 6 and Running 1 for 30 minutes gives no alert; Pending 1 with no Running series fires at 16m; Pending 1 with no Running series gives no alert at 14m; Pending 1 with Running 0 fires at 16m. The `for: 15m` clause stays unchanged.

### Change the fixture's old firing case

The old case at `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:66-85` has Running 1 and expects the alert, so it asserts the behavior this change removes. Replace it with the case where no Running series exists, and add the case with six Pending and one Running that expects no alert, the 14-minute case, and the annotation check. `MAX_PROMTOOL_ROUNDS` is 1,000 (`tests/prometheus/test_k8s_monitoring_alerting.py:263`), so the eval times of 25 minutes or less stay within the budget.

### Description and table text

The `description` annotation states that no Workflow was in the phase `Running`, before the existing list step, and the `k8s/README.md` row states the same condition (`k8s/README.md:330`). The summary stays unchanged so a firing alert still shows the Pending count.

## Rejected alternatives

- Raise the `for` duration or the Pending count. Rejected: mutex `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml:78-79`) can keep a queue Pending for as long as the Running gate holds the mutex, so no fixed short duration separates a queue from a stall.
- Remove the alert. Rejected: the rule still detects a controller that starts no Workflow; that is the case the rule exists for (`k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`).
- Add a recording rule or a new series for the Running phase. Rejected: the controller already serves `argo_workflows_gauge{phase="Running"}` (`tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml:478`), and the two sums keep the rule one expression with no new series.

## Risks / Trade-offs

- A Pending queue behind a Running Workflow that never ends no longer alerts. The admission policy requires a positive `activeDeadlineSeconds` on each WorkflowTemplate in devops (`k8s/devops/admissionpolicy-workflowtemplate.yaml:20-21`), so the Running Workflow ends at its deadline and the Pending queue then alerts.
- The old fixture case asserted the alert in the presence of a Running Workflow. The tasks replace that case in the same group as the rule change.

## Open Questions

None that change the specs or the tasks. An alert for a Running Workflow that stays past its deadline is outside this change.
