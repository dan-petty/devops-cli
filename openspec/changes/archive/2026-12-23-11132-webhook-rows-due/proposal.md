# Proposal: #11132

## Why
A webhook delivery creates a sweep, but the sweep does not know the event (#11132). It runs only the rows that are due by their interval, so a retry command or a reply waits up to the interval of its row. `run_scoped_update`, which ran the row of an event at once, has had no caller since the Service stopped its lanes (#10978).

## What Changes
- The Service gives the event of a delivery to the Workflow, as a name from the fixed list `SWEEP_EVENTS`. The sweep runs the rows that declare that event, before the rows that are due by their interval.
- A retry command makes `implement` due. Another trusted comment makes `refine` due. A published release makes `release_comments` due.
- The sweep of an event waits at most 300 s for the lock of another sweep. A sweep with no event does not wait.
- A mutex in the WorkflowTemplate lets one webhook sweep of a repository have a pod. The others wait with no pod.
- The name of the Workflow holds the event and the delivery, so two events in one tick make two sweeps. A delivery joins a sweep that has no pod yet and does the same work.
- Only a repository of `service.repos` gets a webhook sweep.
- A webhook alone is no new input for a suspended row. A trusted comment is, so it starts a suspended row. Each other event leaves the row suspended until its retry time. The row `intake` is the exception, as before: its due rule reads the issue changes since its last success, so a close, a reopen or a label change by an account other than the Service is new input for it.
- The log line of a sweep that the maintenance pause stops names its event.
- **Removed:** `run_scoped_update`, `SCOPED_UPDATES`, their helpers, `submit_refine_unit` and `comment_one_release`. Also `ServiceManager.enqueue_scoped`, `enqueue_trigger_after` and its timers, the argument `pull_numbers` of `watch_round`, and the parts of the webhook models that nothing reads: `WebhookComment.created_at`, `WebhookRelease.tag_name`, `html_url` and `body`, `GitHubWebhookPayload.check_suite` and `delivery_numbers`, and the class `WebhookCheckSuite`.

One part of the issue is not in this change, and #11199 holds it: no urgent placement wakes a row. `refine` does not see the outcome of `intake` in the same sweep, and no code sends the internal keys `urgent_placed` and `urgent_checked`. The Feasibility section gives the evidence.

The change fits one pull request.

## Capabilities
- Modified: `roadmap-sweep`, `roadmap-scoped-updates`, `roadmap-release-comments`, `roadmap-intake-pods`, `roadmap-refine-pods`, `roadmap-service-counters`, `roadmap-service-limits`, `roadmap-watch-row`, `roadmap-service-webhooks`, `roadmap-service-lanes`, `roadmap-intake-failures`, `roadmap-implement-job/runner-job`, `github-api-metrics`, `project-brain/shared-cache`.

## Impact
The router sends one list request to the Kubernetes API before each create, and its role permits that. More sweeps run: one for each event, less the deliveries that join a waiting sweep. The WorkflowTemplate gets two parameters, a variable and a mutex. No setting changes.

## Feasibility
- `run_due_jobs` already takes a batch of webhook keys, and each row declares its keys in `batch_keys`.
- A comment of a person is new input for a suspended row (`_person_comment_stamps` in `src/devops_cli/roadmap/run.py`, #2754).
- The row `stage` sets the Status of an item whose delivery pull request closed (`sync_statuses` in `src/devops_cli/roadmap/status_sync.py`), and `pull_request.closed` makes that row due. So the scoped watch round is not necessary for it.
- The admission policy `roadmap-service-workflows` permits `workflowTemplateRef` and `arguments` only, so the mutex is in the template.
- `_comment_refusal` in `src/devops_cli/server/routes/webhooks.py` refuses a comment of an author with no write access, of a bot, on a pull request, or with an action that is not `created`. It runs before the consumer gets the delivery.
- `intake` and `refine` in one sweep cannot give the result that the issue asks for. The row `intake` creates a `roadmap-intake` Workflow and returns an empty outcome (`_run_intake_adapter`). The placement comes later, in another pod, and no code reads the output `placed_urgent` of that unit. `_refine_cross_job` can never be true in a sweep.

## Existing Tool Considered
The `synchronization` of Argo Workflows holds the webhook sweeps of a repository apart, and the change adds no queue of its own. The `blocking_timeout` of the valkey-py `Lock` is the bounded wait for the lock of the scheduled sweep. No dependency is new.
