# Design: #4564

## Decisions

1. **`ValkeyClient.lock()` wrapper (`ValkeyLock`)**: `ValkeyClient.lock(name, *, timeout, sleep, blocking, blocking_timeout, thread_local)` builds a `valkey.lock.Lock` on `self._valkey` (using `self.connection_pool`, vetted connections, and configured ACL credentials) and wraps `acquire`, `extend`, `reacquire`, `owned`, and `release` through `self.call(...)` so every lock command raises the `ValkeyError` family (`src/devops_cli/valkey/client.py:215-233`).
2. **Key format**: `RepoRef(repo).valkey_key("lock:record", str(number))` produces `roadmap:v1:lock:record:<owner>/<name>:<n>` (`src/devops_cli/github/repo_ref.py:203-211`), keeping items of different repositories separate (ADR 0022).
3. **Renewal watchdog**: Create the lock with `timeout=60` and `thread_local=False` so a daemon thread can call `extend(60, replace_ttl=True)` every 20 s via an injectable wait loop (`run_renewal_loop`). Stop the thread before releasing the lock.
4. **Pre-lock request-window admit**: `pre_admitted_requests(reads=1, mutations=1)` in `src/devops_cli/github/rate_limiter.py` calls `_request_gate` for the `GET` and `PATCH` before taking the lock and tracks the pre-admitted counts in thread-local storage so `GitHubRateLimiter.acquire` consumes them without double-counting (`src/devops_cli/github/rate_limiter.py:1077-1079`).
5. **Pre-PATCH ownership check and fail-closed outage**: Before `self._send_edit` in `GitHubRoadmapStore._edit_issue` (`src/devops_cli/roadmap/stores/github_store.py:2020`), `guard.check_owned()` calls `lock.owned()`. A `False` return sends no `PATCH` and raises `RoadmapRunError`. Any `ValkeyError` during acquire or `owned()` raises `SharedStateUnavailableError` (exit 75, ADR 0047). Without `roadmap.state.url`, `active_state_client` (`src/devops_cli/roadmap/state_stores.py:46-52`) returns `None` and the writer uses `_JOB_RECORD_LOCK`.
6. **ACL update and contract recording**: Add `~roadmap:v1:lock:record:*` to `router` and `sweep` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py:94-107`), add `router` and `sweep` lock scenarios in `tests/support/valkey_acl_scenarios.py`, and re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against a real `valkey-server`.

## Rejected alternatives

- **Hand-built Lua distributed lock**: Rejected because `valkey-py` (`valkey.lock.Lock`) is already a project dependency with tested atomic Lua scripts for `release` and `extend` (`src/devops_cli/valkey/client.py:26`).
- **Kubernetes Lease for record locking**: Rejected by ADR 0047 (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md`) because each renewal requires an API server write and API access from every writer pod.
- **`thread_local=True` on `valkey.lock.Lock`**: Rejected because `valkey.lock.Lock` stores the lock token in thread-local storage by default, preventing the renewal daemon thread from calling `extend()`.
- **Take lock before admitting in `RequestWindows`**: Rejected because a full request window (`src/devops_cli/roadmap/shared_state.py:292`) can wait for minutes and would hold the record lock key during the wait.
- **Fall back to `_JOB_RECORD_LOCK` when `valkey-roadmap` does not answer**: Rejected by ADR 0047 because a coordination key fails closed with exit 75 (`src/devops_cli/exceptions/roadmap.py:51-62`) when `roadmap.state.url` is configured.
- **Reuse `SharedStateUnavailableError` for a lost lock (`owned() == False`)**: Rejected because the store answered; a lost lock is a typed stop (`RoadmapRunError`), not an unreachable store.
