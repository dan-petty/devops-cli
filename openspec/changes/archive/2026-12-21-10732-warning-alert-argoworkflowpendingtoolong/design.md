# Design

## Context

`ArgoWorkflowPendingTooLong` reads `sum(argo_workflows_gauge{phase="Pending"})`. Many roadmap templates take a semaphore of the ConfigMap `roadmap-limits` (`triage` 1, `research` 1, `refine` 2, `agent` 2, `steward` 1, `task` 1) and a per-item or per-repository mutex. A Workflow that waits for one of them stays `Pending`. When the Service starts more runs than a slot can take, the Pending count stays above 0 while the queue moves.

The Argo Workflows controller exports two lock metrics:

- `argo_workflows_locks_pending{lock_name, type}`: the number of Workflows that wait for the lock.
- `argo_workflows_locks_taken_total{lock_name, type}`: a counter of the times that a Workflow took the lock.

## Goals / Non-Goals

Goals:

- The alert fires when the controller does not start Workflows, or when no lock comes free.
- The alert stays quiet for a queue that moves.

Non-Goals:

- Detect one held lock while other locks move. See Risks.
- Change a semaphore limit, a mutex or a Workflow template.

## Decisions

### D1: Fire on Pending Workflows with no lock take in 30 minutes

```yaml
expr: >-
  (sum(argo_workflows_gauge{phase="Pending"}) > 0)
  unless
  (sum(increase(argo_workflows_locks_taken_total[30m])) > 0)
for: 15m
```

A queue that moves takes a lock at each start, so the right side is above 0 and the rule is quiet. When the controller stops, or when every held lock stays held, no take occurs: 30 minutes after the last take the expression is true, and after `for: 15m` the alert fires. When the counter has no series at all, the right side is empty and the rule fires on the Pending count alone after 15 minutes, as before. The rule reads no `namespace` or `exported_namespace` label.

### D2: Annotations

The `summary` gives the Pending count and states that no Workflow took a lock for 30 minutes. The `description` gives the two causes (the controller does not start Workflows, or a held lock does not come free), says that a queue that moves does not fire the alert, and gives the steps.

### D3: Fixture cases

1. Pending `2x100`, taken `0+1x20 20x80`: quiet at 40m and 60m, fires at 80m.
2. Pending `11x120`, taken `0+1x120`: quiet at 30m and 115m.
3. Pending `0x5 1x30`, no taken series: quiet at 12m, fires at 25m.
4. Pending `0x2 1x10 0x20`: quiet at 30m.

## Rejected alternatives

- **Raise `for` to 30 minutes (first plan).** The queue of 2026-12-21 stayed above 0 for about 36 minutes, so a 30-minute `for` still fires on a queue that moves, and it delays the warning for a real stall.
- **A per-lock rule (`sum by (lock_name)`).** A new per-item mutex starts its taken counter as a new series, and `increase()` reads 0 for the first take, so the rule fires on normal waits. Holders have deadlines from 120 s to 21600 s, so one window does not fit all locks.

## Risks / Trade-offs

- One held lock while other locks move does not fire this alert. The 7-day backtest found waiters on per-item mutexes for more than 6 hours with no take, so a per-lock signal needs its own study (#10868).
- A cluster where no queue moves for 30 minutes because every holder runs a long job (`roadmap-stage` 21600 s) can fire the alert. The 7-day backtest found no such period.

## Open Questions

None.
