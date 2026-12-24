# Proposal

## Why

The Service drops a signed webhook event of a repository that `service.repos` and `infra.repos` do not name, and its log record `Webhook delivery handled.` carries no repository. A reader of the log cannot see whether the App is installed on a repository that must not have it, or whether `service.repos` lacks a repository (#11294). The record already carries the event and the delivery id, so the repository name is the missing field.

## What Changes

- The webhook route sets the `repo` field of the delivery's log record from the payload field `repository.full_name` after the HMAC-SHA256 signature passes and the payload validates, before the managed-repository check. The record of a dropped event then holds `repo`, `event` and `delivery`.
- The answer to GitHub stays the same: HTTP 200 with `{"status": "unmanaged_repository"}` and no repository name, counted under the outcome `rejected`.
- Only a correctly signed request can name a repository in the record. A request with no signature or an invalid signature keeps its refusal and writes no repository name from its body.
- `docs/CLUSTER.md` gives a LogQL query that finds unmanaged repository names in Loki.
- The webhook route tests cover a signed event of an unmanaged repository and a request with an invalid or absent signature.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-webhooks`: the log record of a validly signed delivery of an unmanaged repository carries its repository name, and the Webhook route runbook documents the Loki query for those names.

## Impact

- Code: `src/devops_cli/server/routes/webhooks.py`.
- Logs: the `Webhook delivery handled.` record of a signed delivery that the route drops gains a `repo` value. The HTTP API, the metric labels and the payload model do not change.
- Documents: `docs/CLUSTER.md`, subsection Webhook route.
- Tests: `tests/server/test_server_service.py`.

The change fits one pull request. It touches no dependency, manifest or workflow.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the source at commit `03d85504a` and the test run of `uv run pytest -n 4 -q tests/server/test_server_service.py::test_an_event_of_an_unmanaged_repository_is_acknowledged_and_starts_nothing`, which passed. `_authenticated_payload` verifies the signature and validates the payload, then returns `_acknowledged("unmanaged_repository", CONST_SERVICE_OUTCOME_REJECTED)` for an unmanaged repository (`src/devops_cli/server/routes/webhooks.py:684`). `_read_and_route` assigns `delivery.repo` only after `_authenticated_payload` returns a payload (`webhooks.py:816-819`), so the unmanaged branch returns with `delivery.repo` as None and `_Delivery.conclude` writes the record with no `repo` (`webhooks.py:520-540`).

The issue evidence says the route answers 403 "unmanaged repository" at `webhooks.py:681`. That side detail is stale: #11242 closed as completed changed the answer to HTTP 200 `unmanaged_repository` at line 684, and `docs/CLUSTER.md:142` and the requirement "Managed repository only" of `openspec/specs/roadmap-service-webhooks/spec.md` record the 200 answer. The core premise holds: the record of the dropped event names no repository.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none` and no tool, with two searches: a Python structured logging library for extra fields, and adding a repository name field to a dropped webhook event. Python's standard `logging` module already writes the `extra` fields of the record through `JsonLogFormatter` (`src/devops_cli/server/json_logs.py:33-54`), and `_Delivery.conclude` already passes `repo` (`webhooks.py:537`). Building the change costs about 100 tokens and 20 minutes to build, keep and fix; no library reduces that cost. No internal code is deleted; the change adds one assignment in `webhooks.py` and one sentence with a query in `docs/CLUSTER.md`.
