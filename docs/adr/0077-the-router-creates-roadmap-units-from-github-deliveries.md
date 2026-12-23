---
status: accepted
date: 2026-12-16
decision-makers: [owner]
issue: 4567
tracker: 5233
supersedes: ["0009", "0017"]
body-hash: ec9b4c4cf252aea8ef329e4f99d5561bb72543361dad66acde6859491c12eef6
---

# The router creates roadmap units from GitHub deliveries

## Context and Problem Statement

[ADR 0009](0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md) says that the router checks the secret of each managed repository, and that its delivery target is `ServiceManager.enqueue_trigger`. [ADR 0017](0017-each-subscribed-webhook-event-runs-the-update-scoped-to-it.md) says that scoped intake runs on a lane of the Service. The code differs: the router checks one App webhook secret (#7694), and since #4567 an `issues` delivery creates the `roadmap-intake` unit of its issue. [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) only amends ADR 0009. This record replaces both and restates the rules that stay in force (#5233).

## Decision Drivers

- The router verifies and counts each delivery before any consumer reads it.
- A delivery id records work that was handed over, so it is written after the hand-over.
- One source says what is due ([ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md)): a lost delivery costs at most one sweep.

## Considered Options

- **One router with a route for each provider, which creates the unit of an issue and runs the other scoped updates on their lanes**: chosen.
- **A route for each sender**: rejected, because each would copy the checks, the delivery cache, the log record and the counter.
- **A model for each GitHub event**: rejected, because one model of the fields that the Service reads fits every event.
- **A webhook gateway, Argo Events or WorkflowEventBinding**: rejected, because each is a second receiver, and the last needs argo-server with a public route.
- **A scoped update that writes the last success of its job**: rejected, because the poll would then skip a change that the update did not handle.
- **A Valkey stream or a due mark for each delivery**: rejected, because the sweep finds each lost trigger within 5 minutes and no job writes a due mark (ADR 0049).

## Decision Outcome

Chosen option: "One router with a route for each provider, which creates the unit of an issue and runs the other scoped updates on their lanes", because each rule of the router stays in one place, and a delivery that names one issue costs one unit.

- **One route for each provider.** `create_webhook_router` registers `POST /webhooks/<provider>` for each `WebhookProviderName`. Each request is refused while draining (503), must be `application/json` (415), is capped (413), verified (401) and validated (400). Then a ping is answered, an event with no subscriber is acknowledged, a repeated delivery id is dropped, and the rest is delivered.
- **The App secret signs the delivery.** `HmacSha256` checks `X-Hub-Signature-256` with `hmac.compare_digest` against the one App webhook secret, before it parses the body. With no secret, each request gets 401.
- **Typed payloads.** `GitHubWebhookPayload` is a pydantic v2 model with `extra="ignore"` that declares only the fields that the Service reads. A body that does not validate gets 400 with the failing paths, and no value.
- **Consumers subscribe.** A `WebhookConsumer` declares a name, a provider, its events, an optional refusal and its target. The roadmap consumer refuses the writes of the App bot.
- **The router creates the unit of an issue.** For an `issues` `opened`, `edited` or `reopened` delivery that names an issue, the target creates the `roadmap-intake` Workflow of that issue. The name comes from the input, so a repeated create gets 409 and means "exists". No due mark is written.
- **Another subscribed event runs the update scoped to it, on the lane of its job.** `SCOPED_UPDATES` and `scoped_update_of` hold the table. A scoped update writes no last success, so the sweep still judges each change since the last round. An event with no scoped update stays a hint that wakes the lanes whose rows declare its key.
- **A scoped intake records what it decided.** It adds its issue to the intake record, keeps every other entry, and keeps intake due when another fresh candidate is open. A batch and a scoped pass hold one mutex.
- **A delivery id records a hand-over.** The router records the id of a consumer only after its target returns. During the maintenance pause (`roadmap:pause`) the target creates nothing and the router answers 200 `paused`. After a failed create it answers 500. Neither records an id or a mark, so the sweep finds the work through `due_jobs`.
- **Each delivery is logged and counted.** One INFO record has `provider`, `event`, `action`, `delivery`, `repo` and `outcome`, never the body or the signature. `devops_cli_service_webhook_deliveries_total` carries `provider`, `event` and `outcome`.
- **The sweep stays.** It finds a lost delivery and each change that no event scopes. It is the poll of the Service until #4574.

### Consequences

- Good, because an issue that opens gets its unit in one create, and a rollout drops no queued intake.
- Good, because a failed create or a pause leaves no mark that hides the work.
- Bad, because the create is a Kubernetes API call in the request, in a worker thread, with a connect bound of 5 s and a read bound of 10 s.
- Bad, because an edit wakes no lane: refine and retitle find it at the next sweep.

### Confirmation

- `tests/roadmap/test_roadmap_intake_pod.py`: the create, the pause, the failed create, the 409, the repeated id and the worker thread.
- `tests/server/test_server_service.py` and `tests/roadmap/test_roadmap_run_scoped_update.py`: the delivery of each event, and the record rules of scoped intake.

## More Information

- The change `openspec/changes/4567-roadmap-intake-pods/` and the specs `roadmap-intake-pods` and `roadmap-scoped-updates`.
- The issues #4567, #4568, #4574 and #5233.

## Status History

2026-12-16: Supersedes ADR 0009 and ADR 0017 (#4567).

2026-12-16: Living detail moved to openspec/changes/archive/2026-12-16-4567-roadmap-intake-pods/ (#4567).
2026-12-22: Fact out of date: the reconcile sweep runs on a cluster schedule instead of the Service poll (#4574).
2026-12-23: Fact out of date: `SCOPED_UPDATES` and `scoped_update_of` are gone. An event other than the intake actions of `issues` creates a sweep that gets the event and runs the rows that declare its key (#11132).
