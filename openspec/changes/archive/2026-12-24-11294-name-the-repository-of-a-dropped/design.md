# Design

## Context

See `proposal.md` for why the record lacks the repository name. The current flow (source at commit `03d85504a`):

- `_Delivery` holds the request fields and `_Delivery.conclude` writes one `Webhook delivery handled.` record with `provider`, `event`, `action`, `delivery`, `repo` and `outcome`, inside `repo_scope(self.repo)` (`src/devops_cli/server/routes/webhooks.py:508-540`).
- `_authenticated_payload` verifies the HMAC-SHA256 signature, validates the payload, refuses an unconfigured installation, and returns `_acknowledged("unmanaged_repository", CONST_SERVICE_OUTCOME_REJECTED)` for a repository outside `service_manager.managed_repos` (`webhooks.py:660-685`). It does not receive `_Delivery`.
- `_read_and_route` assigns `delivery.repo` only after `_authenticated_payload` returns a payload (`webhooks.py:816-819`), so the early unmanaged reply leaves `delivery.repo` as None and the record has no `repo`.
- A missing signature is refused before the body is read (`_refuse_verifier`, `webhooks.py:574-584`), and an invalid signature is refused before the JSON body is parsed (`webhooks.py:672-677`). `HmacSha256.verify` returns False for an absent signature or an absent secret (`webhooks.py:87-94`).
- `JsonLogFormatter` writes `repo` from the record because it is in `CONTEXT_LOG_KEYS` (`src/devops_cli/server/json_logs.py:15-27`), and `RepoContextFilter` replaces `repo` with the casefolded key when a repository scope is open (`src/devops_cli/telemetry/repo_context.py:37-46`), as it does for an accepted delivery.
- The Webhook route subsection of `docs/CLUSTER.md` describes the 200 `unmanaged_repository` answer and the rejected count (`docs/CLUSTER.md:142`), and gives no Loki query for the dropped repositories.

## Goals / Non-Goals

**Goals:**

- The record of a dropped unmanaged delivery names its repository in `repo`, next to `event` and `delivery`.
- The repository name enters the record only after the signature and the payload validate.
- The answer to GitHub and the metric outcome do not change.
- `docs/CLUSTER.md` gives one LogQL query that lists the dropped repositories.

**Non-Goals:**

- No change to the `Service.repos` setting, the managed-repository selection, the redeliver row or the alert rules.
- No new log key, metric label or HTTP field. The record keeps the existing six context keys of a delivery.
- No truncation rule for `repo` beyond what a valid repository name needs; managed deliveries already write `repository.full_name` as it is.

## Decisions

### Set `delivery.repo` inside `_authenticated_payload` after validation

Pass `delivery` to `_authenticated_payload` and set `delivery.repo = payload.repository.full_name if payload.repository is not None else None` right after `model_validate_json` succeeds and before `_installation_refusal`. Then pass the delivery at the call in `_read_and_route` and remove the duplicate assignment at `webhooks.py:819`.

Why here: the unmanaged check returns from `_authenticated_payload` at `webhooks.py:684`, so the assignment must happen before that return. The two checks before the assignment guarantee the trust boundary that the issue requires: the absent-signature path returns 401 at `webhooks.py:582-583` before the body is read, the invalid-signature path returns 401 at `webhooks.py:672-673` before parsing, and a body that fails validation returns 400 at `webhooks.py:674-677` before `repo` is set. A signed delivery that fails the installation check (`webhooks.py:678-679`) now also carries `repo` in its record; it is the same signed GitHub sender and the same dropped event, so the extra field is true and useful. A ping or a repository-less App event keeps `repo` as None.

### Keep `repository.full_name` as the value

Use `payload.repository.full_name` (`owner/name`) because it is the spelling of `service.repos` and `infra.repos` that the operator compares it with (`webhooks.py:682`, `docs/CLUSTER.md:142`). The production JSON handler casefolds it through `RepoContextFilter` (`src/devops_cli/telemetry/repo_context.py:37-46`), exactly as for accepted deliveries; the raw record in tests holds the payload spelling. With a bare name, two owners that share a repository name look the same, and an operator cannot compare the value with a configuration entry.

### Keep the answer and the outcome unchanged

`_acknowledged("unmanaged_repository", CONST_SERVICE_OUTCOME_REJECTED)` at `webhooks.py:684` keeps its HTTP 200 body with no repository name, and `CONST_SERVICE_OUTCOME_REJECTED` keeps the counter and the `RoadmapServiceWebhookEventMissing` meaning. The change sets a field that `_Delivery.conclude` already writes (`webhooks.py:537`); it adds no field, no header and no metric label.

### Document one LogQL query

Add a sentence and a query to the Webhook route subsection of `docs/CLUSTER.md`, next to the paragraph at line 142. The query parses the Service's JSON record with `| json`, keeps the delivery logger and the `outcome="rejected"` records with a non-empty `repo`, and formats `{{.repo}} {{.event}} {{.delivery}}`. `repo != ""` and `outcome="rejected"` select the signed deliveries that the route dropped, because an unsigned request writes no `repo` and a managed accepted delivery has another outcome. The `logger="devops_cli.server.routes.webhooks"` filter keeps `diff` and other Service records out. The query is a reader command in the runbook; no code reads it.

## Rejected alternatives

- **Assign `delivery.repo` before the signature check, or parse the body first to log the sender's claim.** Rejected: a request with no secret can put any repository name into the log. `HmacSha256.verify` returns False when the signature is absent or the secret is empty (`webhooks.py:90-91`), and `_refuse_verifier` answers 401 before the body read (`webhooks.py:582-583`). It also contradicts the issue requirement that the name comes only from a request with a correct signature.
- **Log a bare repository name instead of `owner/name`.** Rejected: two owners can have the same name, and the value no longer matches `service.repos` (`webhooks.py:682`) that the reader compares it with.
- **Add a new `status` or `reason` log key for `unmanaged_repository`.** Rejected: the issue asks for the `repo` field only. `event`, `delivery`, `repo` and `outcome` already identify the dropped record; a new key needs a change to `CONTEXT_LOG_KEYS` (`src/devops_cli/server/json_logs.py:15-27`) and changes the record contract that an existing test asserts at `tests/server/test_server_service.py:1294-1328`.
- **Log the repository in the `_installation_refusal` warning path only.** Rejected: that check handles a different refusal and never sees the managed-repository branch (`webhooks.py:624-657`), so it changes nothing for an unmanaged repository.

## Risks / Trade-offs

- [An operator queries Loki and sees a casefolded `repo`.] → The Service log handler already casefolds every repository-scoped `repo` (`src/devops_cli/telemetry/repo_context.py:37-46`), so the query matches the spelling that the logs and metrics of a managed repository use. `service.repos` entries are compared in the same casefolded form when an operator checks them.
- [A signed delivery of an unconfigured installation now has `repo` in its record too.] → This is the same GitHub sender and a dropped event, and the field is accurate. The existing answer and count do not change.
- [A repository name longer than the log limit.] → The field is written as it is, as a managed delivery already does at `webhooks.py:537`. The route's sender is GitHub with a valid HMAC signature, and the model holds a string.

## Open Questions

None.
