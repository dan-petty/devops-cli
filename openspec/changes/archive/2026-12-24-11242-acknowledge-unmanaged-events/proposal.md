# Proposal: #11242

## Why

The GitHub App sends events of each repository that it is installed on. The Service refuses an event of a repository that is not in `service.repos` with HTTP 403. GitHub keeps this answer as a failed delivery, and the row `redeliver` asks for the same event again, up to 5 times. The Service refuses each one again.

These requests use the shared window of write requests, which has 400 places in 1 hour. On 2026-12-24, `redeliver` sent 1118 of about 1900 write requests of the Service in 6 hours. The window was near its limit in most hours after 2026-12-23 16:00 UTC, and each job with a write waited for it.

## What Changes

- The webhook route answers a signed event of an unmanaged repository with HTTP 200 and the status `unmanaged_repository`. It starts nothing. It still counts the outcome `rejected`, as before.
- The signature check and the installation check stay before this answer and do not change.
- `docs/CLUSTER.md` names the new answer. It also said that this refusal has the code 401, which was wrong.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `roadmap-service-webhooks`: the answer for an unmanaged repository.

## Impact

- GitHub records these events as delivered, so `redeliver` never sees a new one.
- The present backlog clears itself. An entry with less than 5 attempts gets HTTP 200 at its next attempt, and the row removes it. An entry with 5 attempts gets no more attempt and leaves the ledger 3 days after its first failure.
- No alert, dashboard or rollout check changes, because the outcome stays the same.
- The answer of the route meets the criteria 1 and 3 of the issue: GitHub records no new failed delivery, so the row and the gauge get none. An event of an installation that is not configured keeps HTTP 403 on purpose (see the design).
- A caller with a wrong signature still gets HTTP 401 and learns nothing about the managed repositories.
- An event of a repository that `service.repos` gets later is not sent again. The sweeps read the state of a new repository, so no event is necessary.

## Feasibility

**Premise verdict:** holds

- `_authenticated_payload` in `src/devops_cli/server/routes/webhooks.py` returned `_rejected(403, "unmanaged repository")`.
- `AppDelivery.succeeded` in `src/devops_cli/github/hook_redelivery.py` accepts only a 2xx status, and `_merge_pending` removes an entry after a newer success.
- The route already answers HTTP 200 for a signed event with no subscriber (`no_subscriber`).

## Existing Tool Considered

The alternatives check of the issue found no tool. The change replaces one answer and builds no new code.
