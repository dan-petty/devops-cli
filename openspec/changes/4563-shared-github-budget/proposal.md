# Proposal: #4563

## Why

The roadmap Service paces its GitHub requests with a file of one pod (`RequestBudget`, `src/devops_cli/server/service.py`), and each stage Job keeps a budget of its own (`install_request_budget`, `src/devops_cli/roadmap/stage/stage_job.py`). The GraphQL hold is in memory (`RoundPause._until`), the halt of the identity is a file (`service-halt.json`), and the delivery cache is in memory (`DeliveryLRUCache`, `src/devops_cli/server/routes/webhooks.py`). When the roadmap jobs run in many pods, each pod can pass the shared cap of the App installation. #4563 moves this state into `valkey-roadmap`, which #7294 built. ADR 0047 names these keys coordination keys, which fail closed with exit 75, and the delivery ids cache keys, which fall back to the local tier.

## What Changes

The item is too large for one safe pull request: the body gives about 200,000 tokens and 9 hours. The pods can send a new ACL user only after an agent pushes its generated password (`devops k8s push-secrets`), so the change goes in two parts. Each part is one pull request of #4563.

Part 1, this pull request, stands alone and changes no pod:

- A new module `src/devops_cli/roadmap/shared_state.py` keeps the shared keys of one installation. `RequestWindows` keeps the moving windows of the GitHub requests with the open library `limits` on the pool of the `ValkeyClient`: one window for all requests in an hour, and two windows for the requests that make content, in a minute and in an hour. A request takes a place in each window that counts it, or waits. A stop ends the wait, and a cut refuses each request. `SharedState` keeps the GraphQL hold, the halt, the sentinel and the measure of the clock skew. `DeliveryMarks` keeps the delivery ids with a local fallback.
- A coordination key fails closed: a failed command, or a store with no sentinel, raises the new `SharedStateUnavailableError` with exit status 75 (`CONST_EXIT_TEMPFAIL`).
- `ValkeyClient` gives its pool (`connection_pool`) and runs a call of a library with its own mapping of failures (`call`), so `limits` dials no address that the client did not vet.
- The ACL of `valkey-roadmap` gets the users `router` and `sweep`, with generated passwords of `token_urlsafe(32)` in the row `devops/valkey-roadmap-auth`. `router` also reaches `roadmap:pause`, the maintenance pause of the Service, which no user of the store reaches now.
- A new command `devops roadmap halt` shows the halt of an installation, and deletes it with `--clear --confirm`.
- The dependency `limits[valkey]==5.8.0`.

Part 2, the next pull request of #4563, needs the pushed passwords:

- The Service and the stage Job admit each GitHub request through `RequestWindows`, and the settings of the content windows. The Service reads the hold and the halt through `SharedState` at the start of each round, and the router marks deliveries through `DeliveryMarks`.
- The pods send `router` and `sweep`, with the label and the egress rule to the store.
- It removes `RequestBudget`, its refund, `RoundPause._until`, `service-halt.json`, the `StateRecord` kinds `budget` and `halt`, `DeliveryLRUCache`, the per-pod budget of the stage Job and the ledger file of the runner Job.
- It adds the gauges of the halt and the clock skew, the two alerts, `devops k8s valkey-roadmap-check`, the write of the sentinel and the 24-hour live proof.

The change adds a command, an error and a Secret row, which a consumer observes, so it carries spec deltas.

## Capabilities

### New Capabilities

- `roadmap-state/coordination`: the shared keys of one installation in `valkey-roadmap`: the request windows, the GraphQL hold, the halt, the sentinel, the clock skew, the delivery marks and the command that clears a halt.

### Modified Capabilities

- `roadmap-state/store`: the aclfile gets the users `router` and `sweep`, and the Secret row gets their generated passwords.

## Impact

- Code: `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/commands/roadmap_halt.py`, `src/devops_cli/commands/roadmap.py`, `src/devops_cli/valkey/client.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/`.
- Dependencies: `limits[valkey]==5.8.0` (MIT). It brings `deprecated` and `wrapt`.
- Documents: `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, `k8s/README.md` and the generated command references.
- No manifest changes, and no pod reads the new keys of the Secret. After the merge, an agent runs `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the push (SECURITY.md, Agent Steps). The push generates the two passwords, writes them and the new aclfile, and restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`. No agent sees a value.

## Feasibility

- `limits` 5.8.0 accepts an existing pool and a key prefix (`RedisStorage(uri, connection_pool=..., key_prefix=...)`, `limits/storage/redis.py`), and selects valkey-py for the scheme `valkey://`. A probe on the fake server put the keys of three clients in one window (`roadmap:v1:limits:LIMITER/<installation>/all/3/1/minute`) and refused the fourth hit.
- `acquire_moving_window.lua` of `limits` 5.8.0 gets the timestamp as `ARGV[1]` from `time.time()` of the caller. So the window uses the clock of the caller, and the module measures the skew against `TIME`.
- Valkey 9 has `SET ... EXAT`, `SET ... NX`, `EXPIREAT ... GT` and `EXPIRETIME`. The probe on fakeredis 2.41.0 gave `OK`, `None`, `1`, `0` and the expiry for these commands.
- The Service pod sends the user `brain` (`k8s/devops/configmap.yaml`, `roadmap.state.username`). Its ACL holds only `~roadmap:v1:brain-*` (`ROADMAP_STATE_VALKEY_ACL_TEMPLATE`), so no current user reaches the new keys, and the Service cannot move to them before the push of part 1.
- The draft ADR of #5245 that this plan first followed merged as ADR 0047 on 2026-12-03. It makes the delivery ids cache keys and the windows, holds and halts coordination keys. This change follows it.

## Existing Tool Considered

`limits` (MIT, maintained, last release 5.8.0 on 2026-02-05) keeps the moving windows. The alternatives check of the issue gives the verdict `in-use` and lists what it lacks: the hold with `EXAT`, the halt, the delivery marker, the sentinel, the wait that a stop can end, the ACL and the alerts. Valkey commands cover the hold, the halt, the marker and the sentinel, and `cachetools.TTLCache` covers the local fallback of the marker. The built part of part 1 is about 300 lines of code and 300 lines of tests: about 120,000 tokens and 3 hours to build, about 5,000 tokens a month to keep and about 10,000 tokens to fix. Part 1 deletes no internal code. Part 2 deletes `RequestBudget`, `RoundPause._until`, the halt record, `DeliveryLRUCache` and the per-pod budget of the stage Job.
