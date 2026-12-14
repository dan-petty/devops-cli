# Proposal: Valkey item read model in valkey-roadmap (#4582)

## Why
The roadmap Service read API (ADR 0029, `#4586`) must answer from `valkey-roadmap` with no GitHub request so both router replicas return the same data. Today open items live only in GitHub and in per-lane listing snapshots (`valkey-devops`), not in `valkey-roadmap`.

## What Changes
- Add `src/devops_cli/roadmap/stores/item_read_model.py` using `roadmap_state_tier()` (never `shared_cache_tier()`).
- Store each open item hash at `roadmap:v1:item:<owner>/<name>:<n>` (via `RepoRef.key`) with a 1-day TTL (86400 s) refreshed on every write, and with no issue body field.
- Replace the open-number set `roadmap:v1:items:<owner>/<name>` atomically with `RENAME` from a temporary key prefixed with `roadmap:v1:items:`.
- Update the item hash from signed `issues` webhook deliveries (`GitHubWebhookPayload.label` added with `extra="ignore"`), logging one warning line on Valkey errors without interrupting listing rounds or webhook deliveries.
- Add `~roadmap:v1:item:*`, `~roadmap:v1:items:*`, and `+rename` after `-@dangerous` to the `router` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` and re-record the real `valkey-server` ACL contract fixture.
- Record the ~2 MB read-model memory plan comment next to `maxmemory 128mb` in `k8s/devops/valkey-roadmap/valkey.conf`.

## Existing Tool Considered
`valkey-py` (MIT, maintained, already in use) supplies hash, set, TTL, `RENAME`, and ACL operations. The read-model schema, `RepoRef` key rule, webhook payload update, `router` ACL line, and memory plan entry are project code.
