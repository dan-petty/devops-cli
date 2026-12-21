# Proposal: #10732

## Why

The warning alert `ArgoWorkflowPendingTooLong` fires when `sum(argo_workflows_gauge{phase="Pending"}) > 0` for 15 minutes (`k8s/devops/monitoring/prometheus-rules-values.yaml`). Issue #10732 reports it on 2026-12-19, and it fired again on 2026-12-21.

Cause: a Workflow that waits for a mutex or a semaphore slot stays in the phase `Pending`, and a queue of such Workflows keeps the Pending count above 0 while the queue moves. On 2026-12-21 at 02:31 UTC, 11 intake Workflows waited for the `roadmap-limits/triage` semaphore (limit 1). One intake ran each 3 minutes, so the queue moved, but the count stayed above 0 for about 36 minutes and the alert fired. The owner trace of 2026-12-19 on #10732 found the same queue on the `research` semaphore. The rule reads only the Pending count, so it cannot tell a queue that moves from a held lock or a controller that does not start Workflows.

The first plan of this change raised `for` to 30 minutes. That plan blamed the `branch-gate` mutex and recorded that the controller metrics have no synchronization label. Both premises are wrong: the live Pending Workflows wait for roadmap semaphores, and the controller exports `argo_workflows_locks_taken_total` and `argo_workflows_locks_pending` with the label `lock_name`. A 30-minute `for` also fires on the 36-minute queue of 2026-12-21.

## What Changes

- The rule `ArgoWorkflowPendingTooLong` keeps its name, `for: 15m`, severity `warning` and labels. Its expression becomes `(sum(argo_workflows_gauge{phase="Pending"}) > 0) unless (sum(increase(argo_workflows_locks_taken_total[30m])) > 0)`: it fires when Workflows stay Pending and no Workflow took a lock in the last 30 minutes. Its `summary` and `description` state that condition. A comment above the rule gives the cause and #10732.
- `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` holds four Pending cases: the alert fires when lock takes stop for 30 minutes, stays quiet for a queue whose lock takes go on, fires when Pending Workflows have no lock series, and stays quiet when the Pending count falls to 0 within 15 minutes.
- The `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md` states the new condition and step.
- The capability `argo-workflow-alerts` removes its Pending requirement and adds the lock-take requirement.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-alerts`: `ArgoWorkflowPendingTooLong` fires when Workflows stay Pending and no Workflow took a lock in 30 minutes, and not for a queue whose lock takes go on.

## Impact

- Changed rule: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Changed test fixture: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- Changed document: `k8s/README.md`, the Alerting table.
- Changed capability: `argo-workflow-alerts`.
- No change to the alert name, the severity, the recording rule `devops_cli:roadmap_pending_work:sum`, the mutexes, the semaphores or the Workflow templates. Argo CD syncs the Prometheus Application with the new values after merge.

## Feasibility

**Premise verdict:** holds, with the cause corrected.

- Live, 2026-12-21 02:31 UTC: `kubectl -n devops get workflows` listed 11 intake Workflows `Pending` with the message `Waiting for devops/ConfigMap/roadmap-limits/triage lock. Lock status: 0/1`, and one intake `Running`. The intake Workflows of 02:20 to 02:31 UTC started one after the other, about 3 minutes apart.
- Prometheus has `argo_workflows_locks_pending` and `argo_workflows_locks_taken_total` with the labels `lock_name` and `type` (`mutex` or `semaphore`).
- Backtest over 7 days with a 5-minute step: the new expression was true for 0 minutes. The old expression fired on each queue of more than 15 minutes.
- A per-lock form (`sum by (lock_name)`) is not used: a new per-item mutex starts its taken counter as a new series, `increase()` reads 0 for its first take, and the backtest found waiters on per-item mutexes for more than 6 hours with no take. #10868 tracks the lock names of the controller, and a comment there holds this data.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the body of #10732 gives verdict `none`. The change uses the metrics that Argo Workflows already exports and the existing Prometheus rule, promtool tests and `pint` hook. It builds no tool and adds no dependency. Internal code deleted: none.
