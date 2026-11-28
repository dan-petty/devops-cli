# Design

## Decisions

1. **Route non-scoped webhooks via `JobRow.batch_keys`:** `routed_lanes(key, lanes, groups)` inspects `service_lanes(groups)` and selects only lanes with at least one row declaring `key` in `batch_keys`. `roadmap_consumer` never calls `enqueue_trigger(..., lane=None)`. For `payload.says_issue_left` (`transferred` / `deleted`), each configured lane receives an explicit `lane=woken` trigger so `TriggerBatch.left` drops the removed issue number from each lane's snapshot (#7337). Other unrouted events wake no lane.
2. **Filter `lanes_to_wake` by `batch_keys` and due stamps:** When `key` is provided, `lanes_to_wake` checks `row.name != job` and matches rows where `key in row.batch_keys` or `row.name` is a due-stamp target of `job` (`intake` -> `refine`). Callers omitting `key` keep existing behavior.
3. **Run `TriggerBatch.subjects` before poll rows in `run_due_jobs`:** When `batch` is a `TriggerBatch` with non-empty `subjects`, `_execute_due_rows` runs batch-matched due rows ahead of poll-interval rows and passes `subjects` (sorted `tuple[int, ...]`) to row runners.

## Rejected alternatives

- **Add a duplicate event-to-lane map outside `DEFAULT_DUE_TABLE`:** Duplicates `batch_keys` and risks drift when rows or settings change.
- **Run subject work inside the HTTP webhook handler:** Blocks request handling and bypasses worker queues and failure tracking.
