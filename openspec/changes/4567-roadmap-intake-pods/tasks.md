# Tasks

## 1. Run one intake pass as a step (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/steps/premise.py`,
`src/devops_cli/commands/roadmap_step_premise.py`. Changes: `src/devops_cli/roadmap/steps/intake.py`,
`src/devops_cli/commands/roadmap_step_intake.py`, `src/devops_cli/commands/roadmap_step.py`,
`src/devops_cli/lang/en/help.py`, `tests/roadmap/test_roadmap_intake_pod.py`.

- [x] 1.1 Add the failing tests `test_batch_and_scoped_intake_step_contract_and_no_refine_mark` and
  `test_intake_step_cli_executes_and_maps_exit_codes_and_batch_guards` to
  `tests/roadmap/test_roadmap_intake_pod.py`. They assert that a batch pass passes
  `DEFAULT_ROADMAP_INTAKE_LIMIT`, that a placed P0 fix writes no `refine_due` stamp and no due key while
  `due_jobs` names `Job.REFINE`, that a scoped pass writes no last success and keeps every other entry of
  the record, and that the command exits 0, 75 and 1.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py -k "step_contract or step_cli"`
- [x] 1.2 Add `run_intake_step` (`src/devops_cli/roadmap/steps/intake.py`) and the command
  `devops roadmap step intake` (`src/devops_cli/commands/roadmap_step_intake.py`), and register it in
  `src/devops_cli/commands/roadmap_step.py`. The step restores Status New for a reopened item in a batch and
  in a scoped pass.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py tests/roadmap/test_roadmap_run_intake_row.py`

## 2. Build and submit the unit (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/alternatives_submit.py`.
Changes: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/intake_submit.py`,
`src/devops_cli/roadmap/run.py`, `tests/roadmap/test_roadmap_intake_pod.py`.

- [x] 2.1 Add the failing tests `test_launcher_passes_casefolded_repo_and_repo_path_and_409_on_duplicate`,
  `test_intake_row_submits_only_when_intake_due_and_retries_deadline_failure` and
  `test_intake_is_due_for_a_record_with_no_newest_issue_only_when_the_row_never_succeeded` to
  `tests/roadmap/test_roadmap_intake_pod.py`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py -k "launcher or intake_row_submits or intake_is_due"`
- [x] 2.2 Add `intake_workflow` and `intake_job_name` to `src/devops_cli/k8s/cluster_job.py`, add
  `submit_scoped_intake` and `submit_batch_intake` to `src/devops_cli/roadmap/intake_submit.py`, and replace
  the body of `_run_intake_adapter` with the submit of the batch unit when `_intake_due` is true. Make a record
  with no newest issue due for a row that never succeeded.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py tests/roadmap/test_roadmap_run_scoped_update.py`

## 3. Create the unit in the router (behavior)

Kind: behavior. Reads: `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/pause.py`.
Changes: `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/intake_submit.py`,
`tests/roadmap/test_roadmap_intake_pod.py`, `tests/server/test_service_shared_state.py`.

- [x] 3.1 Add the failing tests `test_router_intake_unit_delivery_hold_error_409_and_dedupe` and
  `test_router_creates_the_unit_off_the_event_loop` to `tests/roadmap/test_roadmap_intake_pod.py`. They assert
  one unit for a delivery, no delivery id during the maintenance pause and after a failed create (HTTP 503 of the
  API server), the delivery id after a create and after a 409, one unit for a repeated delivery id, no due key, and a create on a
  thread other than the event loop. Adapt `test_valkey_down_stops_round_with_exit_75_while_router_returns_202_and_deadline_runs`
  to a router that makes a unit.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py tests/server/test_service_shared_state.py -k "router or valkey_down"`
- [x] 3.2 Call `submit_scoped_intake` from the roadmap consumer for an `issues` `opened`, `edited` or
  `reopened` delivery, read the maintenance pause in `submit_scoped_intake`, answer 200 `paused` for a hold, and run
  `_route` in a worker thread with `run_in_threadpool`.
  Verification: `$ uv run pytest -n 4 tests/server tests/roadmap/test_roadmap_intake_pod.py`

## 4. Remove the in-process scoped intake and the intake lane (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/service.py`. Changes:
`src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/steps/intake.py`, `tests/support/roadmap_run.py`,
`tests/roadmap/test_roadmap_run_lane_table.py`, `tests/roadmap/test_roadmap_run_service.py`,
`tests/roadmap/test_roadmap_run_webhook_keys.py`, `tests/roadmap/test_roadmap_run_job_counts.py`,
`tests/roadmap/test_roadmap_run_row_cadence.py`, `tests/roadmap/test_roadmap_run_intake_row.py`,
`tests/telemetry/test_service_counter_series.py`.

- [x] 4.1 Add the failing test `test_intake_scoped_update_and_intake_lane_removed_while_shared_queue_stays`
  to `tests/roadmap/test_roadmap_intake_pod.py`. It asserts that `SCOPED_UPDATES` holds no row of the job
  `intake`, that `service_lanes()` holds no lane `intake` and puts the row in the lane of `retitle`, and that
  `enqueue_scoped` still fills `_pending_scoped`. Change the tests of the lane table, the wiring, the wake keys
  and the job counts to the new lanes, and run the tests of what intake decides through the helper
  `run_intake_adapter` of `tests/support/roadmap_run.py`, which runs `run_intake_step`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_intake_pod.py -k removed_while_shared_queue_stays`
- [x] 4.2 Delete `_SCOPED_INTAKE`, `_intake_one`, `_apply_round` and `_restore_reopened_statuses` from
  `src/devops_cli/roadmap/run.py`, the lane `intake` from `service_lanes()`, and the edit wake from
  `scoped_update_wakes_lanes`. Delete the test of the queue of the intake row in
  `tests/roadmap/test_roadmap_run_row_cadence.py`, because the Service no longer counts that queue. Keep
  `enqueue_scoped` and `_pending_scoped`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_lane_table.py tests/roadmap/test_roadmap_run_service.py tests/roadmap/test_roadmap_run_webhook_keys.py tests/roadmap/test_roadmap_run_job_counts.py tests/roadmap/test_roadmap_run_row_cadence.py tests/roadmap/test_roadmap_run_intake_row.py tests/telemetry/test_service_counter_series.py`

## 5. Add the WorkflowTemplate (manifest)

Kind: manifest. Changes: `k8s/devops/workflowtemplate-roadmap-intake.yaml`, `k8s/devops/kustomization.yaml`.

- [x] 5.1 Add WorkflowTemplate `roadmap-intake` with `activeDeadlineSeconds: 900`, `command: [devops]`,
  the mutex `intake-{{workflow.parameters.repo}}`, the semaphore `triage`, `ttlStrategy.secondsAfterSuccess: 600`,
  one container with the model key and the App key, and a `when` that quotes the `item` parameter. Register it in
  the kustomization.
  Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 6. Record the decision (docs)

Kind: docs. Changes: `docs/adr/0077-the-router-creates-roadmap-units-from-github-deliveries.md`,
`docs/adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md`,
`docs/adr/0017-each-subscribed-webhook-event-runs-the-update-scoped-to-it.md`, `docs/adr/README.md`.

- [x] 6.1 Write ADR 0077, which supersedes ADR 0009 and ADR 0017 and restates their rules that stay in force
  (#5233). Mark both records superseded, and repoint each citation of ADR 0017 in `src/`, `tests/` and `docs/`
  to ADR 0077.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/docs/test_docs_adr_records.py`

## 7. Update the documents (docs)

Kind: docs. Changes: `docs/roadmap/jobs.md`, `docs/roadmap/intake.md`, `docs/CLUSTER.md`,
`docs/ROADMAP_WORKFLOW.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/service-mentions-and-reviews.md`,
`docs/commands/roadmap.md`.

- [x] 7.1 Tell that the router creates the intake unit, that the Service has no intake lane, that a hold leaves
  the work to the next sweep, and which shape the intake unit has (one container, ADR 0061). Regenerate the command
  reference for `devops roadmap step intake`.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- The removal of `enqueue_scoped`, `_pending_scoped`, the timers of `urgent_placed` and the in-round refine rule
  for a placed P0 or P1 item waits for #4568 and #4574. The four other scoped updates still use the queue, and #4568 moves
  refine and the alternatives check, which read that key.

Pending an agent: run `kubectl get workflows.argoproj.io -n devops -l workflows.argoproj.io/workflow-template=roadmap-intake -o wide` over the 7 days after the release that holds this change, and post in one comment on #4567 one result line for each Workflow: the delivery-to-unit time against the 15 s target, the p50 delivery-to-decision time against the 60 s target, the accepted `issues` delivery count against the intake unit count, and the node name `intake-batch` or `intake-scoped` that ran. Earliest start: after that release reaches the cluster. Latest start: before the end of the data retention window of the cluster logs.

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
