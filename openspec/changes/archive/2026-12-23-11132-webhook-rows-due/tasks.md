# Tasks

## 1. Behavior: the event of a delivery

- [x] 1.1 Write the tests from the signed delivery to the rows that the sweep runs, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py -q`
- [x] 1.2 Give the event to the Workflow, and run the rows of the event first
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py tests/roadmap/test_roadmap_run_webhook_keys.py -q`
- [x] 1.3 Name the Workflow from the event and the delivery, join a sweep with no pod, and create a sweep only for a repository of `service.repos`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py tests/server/routes -q`
- [x] 1.4 Wait a bounded time for the lock in the sweep of an event, and add the mutex to the WorkflowTemplate
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py tests/roadmap/test_roadmap_sweep.py -q`
- [x] 1.5 Keep a row suspended for each event but a trusted comment, and give the mutex the name of ADR 0022
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py tests/roadmap/test_roadmap_ledger_retry_after.py tests/roadmap/test_roadmap_suspended_row_comment.py tests/github/test_service_limits.py -q`

## 2. Cleanup

- [x] 2.1 Delete `run_scoped_update`, its helpers and the tests of them
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_scoped_update.py tests/roadmap/test_roadmap_refine_pod.py tests/roadmap/test_roadmap_release_comments.py -q`
- [x] 2.2 Delete the scoped queue and the timers of `ServiceManager`, the argument `pull_numbers` of `watch_round` and the webhook fields that nothing reads
  - Verification: `$ ! git grep -nE 'enqueue_scoped|enqueue_trigger_after|_pending_scoped|_delivered_candidates' -- src tests openspec/specs`

## 3. Documents

- [x] 3.1 Correct the documents, the generated command pages and the status history of ADR 0077
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Correct each text that describes the scoped update, the wake of a lane or the time in the digest, and test the row `intake` with its due rule and the line of the pause
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep_webhook_events.py tests/commands/test_roadmap_pause_skip.py -q`

## Workflow follow-up

- #11199 holds the wakes after an urgent placement: `refine` after `intake`, and the internal keys `urgent_placed` and `urgent_checked`.
- Pending an agent: after the release, read 10 trusted comments. Each one has its unit or a reason line in the log of its sweep within 10 minutes.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
