# Proposal: #4564

## Why
Issue #4564: `_JOB_RECORD_LOCK` in `src/devops_cli/roadmap/stores/github_store.py:164` is a process-local `threading.Lock`. It serializes job record writes inside one process only, not across the roadmap Service pod and Job pods. Moving the record lock to `valkey-roadmap` as a coordination key reduces lost updates across processes while keeping the read-back repair of #4555 as the second guard.

## What Changes
- Add `ValkeyClient.lock()` in `src/devops_cli/valkey/client.py` returning a `ValkeyLock` wrapper around `valkey.lock.Lock` over the client connection pool so lock commands raise the `ValkeyError` family.
- Add `src/devops_cli/roadmap/record_lock.py` implementing the Valkey-backed record lock (`roadmap:v1:lock:record:<owner>/<name>:<n>` via `RepoRef.valkey_key`), 60 s TTL (`thread_local=False`), 20 s daemon renewal thread calling `extend(60, replace_ttl=True)`, fail-closed `SharedStateUnavailableError` (exit 75) when `roadmap.state.url` is set, and process-lock fallback when `roadmap.state.url` is unset.
- Add `pre_admitted_requests` in `src/devops_cli/github/rate_limiter.py` and use it in `GitHubRoadmapStore` (`set_field`, `set_fields`, `set_marks`, `write_issue_body`) so `GET` and `PATCH` admit in `RequestWindows` before acquiring the lock, and check `owned()` before `PATCH` (raising `RoadmapRunError` on lost lock).
- Add `~roadmap:v1:lock:record:*` to ACL users `router` and `sweep` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`), update the ACL contract recording against a real `valkey-server`, and update `docs/SERVICE_PATTERNS.md`.
- Observable behavior changes: record writes with `roadmap.state.url` set coordinate on `valkey-roadmap`, fail closed with exit 75 when the store does not answer, and stop before `PATCH` with `RoadmapRunError` when lock ownership is lost. A spec delta on `roadmap-state/coordination` records this behavior.

## Capabilities

### Modified Capabilities
- `roadmap-state/coordination`: add shared Valkey job record lock, `ValkeyClient.lock()`, renewal, `owned()` pre-PATCH guard, pre-lock request-window admit, fail-closed outage handling, and ACL patterns for `router` and `sweep`.

## Impact
- Runtime: `src/devops_cli/valkey/client.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/roadmap/record_lock.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/k8s/cluster_secrets.py`.
- Tests & fixtures: `tests/support/fakes/valkey.py`, `tests/support/valkey_acl_scenarios.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/roadmap/test_roadmap_state_stores.py`, `tests/roadmap/test_record_lock.py`.
- Docs: `docs/SERVICE_PATTERNS.md`.
- Fits in one pull request.

## Feasibility
Confirmed against `origin/main` (`6bbf45f7c`):
- `src/devops_cli/roadmap/stores/github_store.py:164` defines `_JOB_RECORD_LOCK = threading.Lock()`, used at lines 1376, 1407, 1441, and 1577.
- `src/devops_cli/github/repo_ref.py:203` defines `RepoRef.valkey_key`, which accepts `kind="lock:record"` and `ident=str(number)` to emit `roadmap:v1:lock:record:<owner>/<name>:<n>`.
- `k8s/devops/configmap.yaml:200`, `k8s/devops/cronjob-runner.yaml:44`, `k8s/devops/cronjob-stage.yaml:71`, and `k8s/devops/roadmap-service/deployment.yaml:35` already wire `valkey-roadmap`, `valkey-client: "true"`, and `valkey-roadmap-auth` (`#4563` closed 2026-12-11).
- `valkey.Valkey.lock` in locked `valkey-py` supports `timeout`, `thread_local`, `acquire`, `extend(additional_time, replace_ttl=True)`, `owned`, and `release`.

## Existing Tool Considered
`valkey-py` `Lock` (`https://github.com/valkey-io/valkey-py`, MIT, maintained, already a runtime dependency). It covers distributed lock acquisition, TTL expiration, atomic Lua `extend` and `release`, and `owned()`. This change adds only a thin ~30-line renewal watchdog thread, `ValkeyClient.lock()`, and the `owned()` / admit policy. No internal lock implementation existed before; `_JOB_RECORD_LOCK` remains for workstation runs without `roadmap.state.url`.
