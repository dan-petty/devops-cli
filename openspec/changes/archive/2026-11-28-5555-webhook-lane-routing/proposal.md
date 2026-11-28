# Proposal: #5555

## Why

Non-scoped webhook deliveries in `roadmap_consumer` still enqueue triggers with `lane=None`, waking every lane of the repository, and `lanes_to_wake` wakes every other lane after scoped updates. In addition, `run_due_jobs` ignores `TriggerBatch.subjects` when ordering due rows in a round. Routing webhook wakes through `batch_keys` and processing `TriggerBatch.subjects` first keeps idle lanes asleep for irrelevant events and handles triggered work before poll rows.

## What Changes

- Add `routed_lanes(key, lanes, groups)` in `src/devops_cli/roadmap/run.py` to return only lanes whose `JobRow.batch_keys` declare `(source, event, action)`.
- Filter `lanes_to_wake(job, lanes, groups, *, key=...)` to return only lanes holding a row (`row.name != job`) whose `batch_keys` declare `key` or whose due stamp names the job (`refine_due` from `intake`).
- Route non-scoped webhook deliveries in `src/devops_cli/server/routes/webhooks.py` via `routed_lanes` (or explicit per-lane wake for `payload.says_issue_left` removals) without ever passing `lane=None`. Unrouted deliveries wake no lane.
- Update `run_due_jobs` and `_execute_due_rows` in `src/devops_cli/roadmap/run.py` to extract `TriggerBatch.subjects`, run batch-matched rows before poll-only rows when subjects are present, and forward `subjects` to row runners.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-lanes`: Batch key routing, No unscoped lane wake, Subject first round
- `roadmap-scoped-updates`: Scoped wake filter, The Service runs a subscribed event's scoped update on the lane of its table row, An edit of an Item wakes the other lanes, A critical placement wakes the other lanes

## Impact

- Code: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/routes/webhooks.py`
- Tests: `tests/roadmap/test_roadmap_run_lane_table.py`, `tests/roadmap/test_roadmap_run_webhook_keys.py`, `tests/server/test_server_service.py`, `tests/server/routes/test_webhooks_brain.py`, `tests/server/routes/test_roadmap_consumer_pull_events.py`

## Feasibility

Verified against `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/routes/webhooks.py`, and `src/devops_cli/server/service.py`. `JobRow.batch_keys`, `service_lanes`, `TriggerBatch.subjects`, and `enqueue_trigger(..., lane=...)` already exist.

## Existing Tool Considered

Uses the existing `JobRow.batch_keys` data and in-pod `TriggerBatch` queues rather than adding a parallel routing table or external broker (ADR 0021). Recorded cost from #5555: ~400,000 tokens and 1 day.
