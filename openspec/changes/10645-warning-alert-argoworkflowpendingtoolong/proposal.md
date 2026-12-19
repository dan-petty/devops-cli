# Proposal

## Why

Warning alert `ArgoWorkflowPendingTooLong` fired on 2026-12-19 with 6 Workflows in the phase Pending in namespace `devops` (#10645). The alert is quiet now, and no merged change names it, but the cause remains.

Cause: the `ArgoWorkflowPendingTooLong` rule counts Pending Workflows by duration alone (`k8s/devops/monitoring/prometheus-rules-values.yaml:840`), so a normal queue behind a Running Workflow fires the alert.

WorkflowTemplate `branch-gate` holds mutex `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml:78-79`), so a Running gate Workflow can keep the other gates in the Pending phase. The rule must fire only when Pending Workflows stay Pending and no Workflow runs, which detects a controller that starts no Workflow.

## What Changes

- Change the expression of `ArgoWorkflowPendingTooLong` in group `argo-workflows` of `k8s/devops/monitoring/prometheus-rules-values.yaml` to `sum(argo_workflows_gauge{phase="Pending"}) > 0 unless sum(argo_workflows_gauge{phase="Running"}) > 0`. The rule keeps `for: 15m` and `severity: warning`. A missing or zero `Running` series reads as zero, so the alert still fires when the controller starts no Workflow.
- Change the `description` annotation of the alert to state that no Workflow was in the phase `Running`.
- Update the promtool fixture `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`. The current case holds a Running series and expects the alert. Replace it with cases where six Pending Workflows with one Running Workflow for 20 minutes give no alert, one Pending Workflow with no Running Workflow for 15 minutes gives the alert with severity `warning`, and one Pending Workflow with no Running Workflow for 14 minutes gives no alert. The firing case asserts that the `description` annotation names the no-Running condition. Keep the case where the Pending count falls to 0 within 15 minutes.
- Update the `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md` to state that no Workflow is in the phase `Running`.
- The alert behavior and its annotation change, so the change carries a spec delta for `argo-workflow-alerts`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-alerts`: requirement "A Workflow Pending for 15 minutes warns" fires only when no Workflow is Running, and its description states that condition.

## Impact

- Manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml` (group `argo-workflows`).
- Test fixture: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- Document: `k8s/README.md` (Alerting table).
- No change to `src/`, the recording rule `devops_cli:roadmap_pending_work:sum`, another alert group, or the 15-minute threshold. No new dependency, setting, manifest or egress.

## Feasibility

**Premise verdict:** holds

- The rule is at `k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`, and its expression at `:840` is `sum(argo_workflows_gauge{phase="Pending"}) > 0` with no condition on the `Running` phase.
- The fixture proves the current behavior: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:66-85` gives Pending 2 and Running 1 and expects `ArgoWorkflowPendingTooLong` to fire. `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml:478` shows the controller serves `argo_workflows_gauge{phase="Running"}`.
- The requirement is at `openspec/specs/argo-workflow-alerts/spec.md:24-33`, and `k8s/README.md:330` holds the Alerting row.
- `promtool` version 3.17.0 accepted the new expression in a local `promtool test rules` probe with four cases: Pending 6 with Running 1 for 30 minutes gives no alert; Pending 1 with no Running series fires at 16m; Pending 1 with no Running series gives no alert at 14m; Pending 1 with Running 0 fires at 16m. Command: `promtool --version`.
- `branch-gate` holds the mutex at `k8s/devops/workflowtemplate-branch-gate.yaml:78-79`, and the admission policy requires `activeDeadlineSeconds` on each WorkflowTemplate in devops (`k8s/devops/admissionpolicy-workflowtemplate.yaml:20-21`).
- No merged change names `ArgoWorkflowPendingTooLong`. The snapshot of open issues and pull requests shows #10645 open. One pull request, no new dependency.

## Existing Tool Considered

The alternatives check in #10645 (2026-12-19) records `none` and `Tool: none found`: the searches found only workflow-engine and generic alerting components, and no tool or library supplies or fixes the internal `ArgoWorkflowPendingTooLong` alert rule. The change edits the one PromQL expression and its promtool fixture. Cost: about 10,000 tokens to build, 1,000 tokens each month to keep and fix, and 2 hours elapsed. Internal code deleted: none.
