# Design

## Context

See `proposal.md` - Why. `ArgoWorkflowPendingTooLong` is in group `argo-workflows` at `k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`:

```yaml
- alert: ArgoWorkflowPendingTooLong
  expr: sum(argo_workflows_gauge{phase="Pending"}) > 0
  for: 15m
  labels:
    severity: warning
  annotations:
    summary: "{{ $value }} Argo Workflows in devops stayed Pending for 15 minutes"
    description: "At least one Workflow of devops waited in the phase Pending for 15 minutes: ..."
```

The gauge comes from the Argo Workflows controller, which runs with `--managed-namespace devops` (`k8s/devops/monitoring/prometheus-rules-values.yaml:820-821`). The recording rule `devops_cli:roadmap_pending_work:sum` records the same sum with no label (`k8s/devops/monitoring/prometheus-rules-values.yaml:57-59`, `docs/CLUSTER.md:146`). The fixture cases are at `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:66-96`. The test `test_promtool_accepts_every_alert_rule` writes each group and its fixture into a temporary folder and runs `promtool test rules` over them (`tests/prometheus/test_k8s_monitoring_alerting.py:760-806`), so the fixture is not a standalone promtool input: its `rule_files` entry `argo_workflows.rules.yaml` exists only in that temporary folder.

A Workflow queued on a mutex stays in the phase `Pending` while the running Workflow holds the mutex, and the wait does not count toward `activeDeadlineSeconds` (`k8s/README.md:120`, `k8s/README.md:170`). `WorkflowTemplate` `branch-gate` holds mutex `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml:77-79`) with `activeDeadlineSeconds: 900` (`k8s/devops/workflowtemplate-branch-gate.yaml:88-89`), so a second gate stays `Pending` for up to 900 s and the 15-minute `for` of the rule fires on that wait.

## Goals / Non-Goals

**Goals:**

- `ArgoWorkflowPendingTooLong` fires when `sum(argo_workflows_gauge{phase="Pending"})` stays above 0 for 30 minutes, and not when it stays above 0 for 15 minutes.
- The `summary` and `description` name 30 minutes.
- The promtool fixture proves the 30-minute firing, the quiet case at 25 minutes, the 15-minute quiet case and the cleared quiet case.
- The Alerting row and the `argo-workflow-alerts` spec state 30 minutes, and the live rule shows a `for` of 30 minutes after the release.

**Non-Goals:**

- Change the expression `sum(argo_workflows_gauge{phase="Pending"}) > 0`, the alert name, the severity, the selectors or the `Do this` step of the Alerting row.
- Change the recording rule `devops_cli:roadmap_pending_work:sum` (`k8s/devops/monitoring/prometheus-rules-values.yaml:57-59`).
- Change mutexes, semaphores, `activeDeadlineSeconds` or the Workflow templates.
- Change any code under `src/`.

## Decisions

### D1: Raise `for` from `15m` to `30m`

`for: 30m` is twice the 900 s `activeDeadlineSeconds` of the running `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml:89`), so a gate queued on mutex `branch-gate` does not fire the alert while it holds `Pending`. A Workflow that the controller does not start, or a lock that stays held, still fires after 30 minutes. `promtool` 3.17.0 returned `SUCCESS` for the 30-minute rule with the planned cases (proposal.md, Feasibility).

### D2: Name 30 minutes in the annotations and add a comment on the wait

Change only the two text values of the rule: `summary` becomes `"{{ $value }} Argo Workflows in devops stayed Pending for 30 minutes"`, and `description` replaces each `15 minutes` with `30 minutes` and keeps the operator steps and the pointer to `k8s/README.md, Alerting`. Add this comment directly above the rule:

```yaml
# A Workflow queued on a mutex stays Pending while the running Workflow holds it, and the
# wait does not count toward activeDeadlineSeconds (k8s/README.md, Argo Workflows). The
# running WorkflowTemplate branch-gate can hold its mutex for 900 s, so the 30-minute wait
# leaves a margin over that serialization (#10732).
```

The summary and the description are observable in the alert, and the fixture pins both.

### D3: Fixture cases

In `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`:

- The header comment at line 5 names 30 minutes.
- Rename the fire case to `A Pending count above 0 for 30 minutes fires ArgoWorkflowPendingTooLong`, set the Pending series to `0x5 2x60` and the Running series to `1x70`. Keep `eval_time: 25m` with `exp_alerts: []`: the count is above 0 for 20 minutes there, below 30 minutes. Move the firing assertion to `eval_time: 45m` with the `severity: warning` label and the 30-minute summary and description. The case ends at 45 minutes of a 1-minute interval, 45 rounds of the group, far below `MAX_PROMTOOL_ROUNDS` of 1,000 (`tests/prometheus/test_k8s_monitoring_alerting.py:262-263`, `:812-825`).
- Add the case `A Pending count above 0 for 15 minutes does not fire ArgoWorkflowPendingTooLong` with Pending values `0x2 1x15 0x30` and `eval_time: 16m` and `eval_time: 45m`, each with `exp_alerts: []`. At 16 minutes the count has been above 0 for 14 minutes and is still above 0; at 45 minutes it has been 0 for 28 minutes.
- Rename the cleared case to `A Pending count that falls to 0 within 30 minutes does not fire ArgoWorkflowPendingTooLong` and keep its values `0x2 1x10 0x20` and `eval_time: 30m`.
- Keep the `ArgoWorkflowFailed` and `GitHubSettingsDriftFailed` cases without a change.

On the base, the fire case fails: the 15-minute rule fires at `eval_time: 25m` and its annotations name 15 minutes.

### D4: Alerting row and spec delta

The `ArgoWorkflowPendingTooLong` row at `k8s/README.md:330` changes the description cell to `stayed in the phase Pending for 30 minutes` and the `For` cell from `15m` to `30m`. The `Do this` cell keeps its triage step: a lock or a semaphore slot may stay held.

The spec delta at `specs/argo-workflow-alerts/spec.md` has two sections. `## RENAMED Requirements` renames `A Workflow Pending for 15 minutes warns` to `A Workflow Pending for 30 minutes warns`. `## MODIFIED Requirements` rewrites that requirement with the 30-minute threshold and its annotations, with three scenarios: the promtool 30-minute case, the promtool 15-minute case, and the live rule check `kubectl -n monitoring get prometheusrule -o yaml` after the release. A `## Purpose` in the delta is not used: OpenSpec archive carries a delta Purpose only into a spec that does not exist yet, and prints `delta Purpose ignored; <spec> already has one` for an existing spec (`@fission-ai/openspec/dist/core/specs-apply.js:264-267`).

## Rejected alternatives

- **Keep 15 minutes and exclude mutex queues.** The rule reads `sum(argo_workflows_gauge{phase="Pending"})` with the `phase` selector only (`k8s/devops/monitoring/prometheus-rules-values.yaml:840`), and `devops_cli:roadmap_pending_work:sum` records the same sum (`:57-59`). The key question of #10732 records that the controller metric has no label for the synchronization state, so the rule cannot tell a queued Workflow from a Workflow that the controller does not start.
- **Raise the duration to 60 minutes.** The refine decision of #10732 rejects 60 minutes: it delays detection of a Workflow that the controller does not start by another 30 minutes, and 30 minutes already covers the 900 s gate deadline (`k8s/devops/workflowtemplate-branch-gate.yaml:89`).
- **Leave out the Workflows of templates with long deadlines.** `argo_workflows_gauge` has no template label (`k8s/devops/monitoring/prometheus-rules-values.yaml:840`), so the rule cannot name `branch-gate` or leave out `roadmap-stage`.
- **Shorten `activeDeadlineSeconds` of `branch-gate`.** The 900 s deadline holds a gate that runs the checks of CI for one commit, and the comment at `k8s/devops/workflowtemplate-branch-gate.yaml:88` records a slowest known gate of about 5 minutes. A shorter deadline fails the gate, not the alert.

## Risks / Trade-offs

- A Workflow queued on a mutex or a semaphore of a template with a deadline above 30 minutes can stay Pending past 30 minutes while it holds `Pending` on normal serialization: `roadmap-stage` has 21600 s (`k8s/devops/workflowtemplate-stage.yaml:85`), `roadmap-implement` 14400 s (`k8s/devops/workflowtemplate-roadmap-implement.yaml:57`), and `roadmap-docs`, `rag-ingest` and `infra-drift` 7200 s (`k8s/devops/workflowtemplate-roadmap-docs.yaml:34`, `k8s/devops/workflowtemplate-rag-ingest.yaml:22`, `k8s/devops/workflowtemplate-infra-drift.yaml:22`). #10732 decides the 30-minute threshold and this change keeps those waits out of scope; the `Do this` step of the Alerting row still sends the reader to `kubectl -n devops get workflows` to find the queue.
- A Workflow that the controller does not start gets a warning 15 minutes later than before. #10732 accepts that delay for the 30-minute threshold.
- The `## Purpose` at `openspec/specs/argo-workflow-alerts/spec.md:5` still names 15 minutes after archive, because archive applies requirement blocks only and ignores a delta Purpose for an existing spec. The 30-minute requirement carries the threshold.
- The live check has a time limit: Prometheus keeps the samples only for its data retention window. The Workflow follow-up bullet names the check and its window.

## Open Questions

None.
