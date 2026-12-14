# Tasks

## 1. ValkeyClient lock factory and FakeServer Lua support (`behavior`)

- [x] 1.1 Write failing tests for `ValkeyClient.lock()` building a lock over the client pool and mapping failures to `ValkeyError`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_record_lock.py`
- [x] 1.2 Implement `ValkeyLock` and `ValkeyClient.lock()` in `src/devops_cli/valkey/client.py` and add lock Lua script support to `tests/support/fakes/valkey.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_record_lock.py tests/valkey/test_valkey_contract.py`

## 2. Shared Valkey record lock, renewal, admit order and pre-PATCH guard (`behavior`)

- [x] 2.1 Write failing tests for key format, two-writer serialization, renewal at 20/40/60/80 s, lost lock stopping PATCH with `RoadmapRunError`, pre-lock request-window admit, fail-closed `SharedStateUnavailableError` (exit 75), no-URL `_JOB_RECORD_LOCK` fallback, and read-back repair
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_record_lock.py`
- [x] 2.2 Implement `src/devops_cli/roadmap/record_lock.py`, `pre_admitted_requests` in `src/devops_cli/github/rate_limiter.py`, and wire `GitHubRoadmapStore` in `src/devops_cli/roadmap/stores/github_store.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_record_lock.py tests/roadmap/stores/test_roadmap_github_store_record_writes.py tests/roadmap/test_shared_state.py`

## 3. Valkey ACL pattern and contract recording (`behavior`)

- [x] 3.1 Write failing ACL relation test in `tests/roadmap/test_roadmap_state_stores.py` asserting `RepoRef.valkey_key("lock:record", ...)` matches `router` and `sweep` without hardcoded pattern copies
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py`
- [x] 3.2 Add `~roadmap:v1:lock:record:*` to `router` and `sweep` in `src/devops_cli/k8s/cluster_secrets.py`, add ACL lock scenarios in `tests/support/valkey_acl_scenarios.py` and `tests/valkey/test_roadmap_state_acl_contract.py`, and re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against a real `valkey-server`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py tests/valkey/test_roadmap_state_acl_contract.py`

## 4. Documents and live ACL push (`docs`)

- [x] 4.1 Update `docs/SERVICE_PATTERNS.md` to drop the pending cue for #4564 and run `make lint`
  - Verification: `$ uv run devops docs check && uv run pre-commit run openspec-validate --all-files`
- [x] 4.2 Run `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then `--rotate`, then `--plan` (all unchanged) from the branch before merge, and verify pods with a second agent
  - Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`

## Workflow follow-up

- Pending an agent: 7 to 14 days after the release, prove two live writers of one item take turns as the App and compare `devops_cli_roadmap_record_repairs_total` and Loki `Repaired lost job record mark` lines against the 7 days before the release, posting the counts and lock times on #4564.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
