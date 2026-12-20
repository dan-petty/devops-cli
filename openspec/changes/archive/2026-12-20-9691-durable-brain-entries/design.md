# Design: Durable brain entries with caps, ACL and one writer (#9691)

The design of #9643 (decisions 2, 3, 4, 8 and 14, archived in `openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) and ADR 0072 items 1 to 3 and 5 govern. This file records only what this change decides on top of them.

## Decisions

### 1. Module layout

| Module | Holds | Callers |
| --- | --- | --- |
| `roadmap/brain_store.py` (new) | `propose`, `write_entries`, `record_deny`, `lift_deny`, `check_links`, `expire_entries`, `write_canary`, the rights table, the key builders, `BrainStoreError` | `commands/brain.py`, `brain_proposals.py`, `brain_upkeep.py` |
| `roadmap/brain_proposals.py` | the accept step: `pending_proposals`, `accept_proposals` | the brain upkeep (#9640) |
| `roadmap/brain_upkeep.py` | `_delete_stale_keys` and `_merge_insights_by_jaccard` on the validity fields, the repair call of the canary | `run_repair`, `run_consolidate` |
| `valkey/client.py` | `ValkeyClient.watch_and_run`: `WATCH` over several keys, a read function and one `MULTI`/`EXEC` | `brain_store.py` |

`propose` and the writer use `tier.client` (`ValkeyClient`), and not the commands of `ValkeyCacheTier`. The tier gives `None` for a failed command (`src/devops_cli/valkey/cache.py:218-232`), and the issue wants an error. `SharedState` uses the client the same way (`src/devops_cli/roadmap/shared_state.py:97-100`). A `ValkeyError` becomes `BrainStoreError`, which names the command and never a value.

### 2. Keys and records

The keys follow ADR 0022. A repository scope uses `RepoRef.valkey_key(kind)`, which gives `roadmap:v1:<kind>:<owner>/<name>`. The owner scope uses `service_key(kind)`, which gives `roadmap:v1:<kind>`. The scope text of a record is `<owner>/<name>` or `owner`.

| Key | Holds | Field | Lifetime |
| --- | --- | --- | --- |
| `brain-entries[:<scope>]` | durable entries | entry id (the identifier); the field `_canary` in the owner scope | no TTL |
| `brain-pending-ws[:<scope>]`, `brain-pending-curator[:<scope>]`, `brain-pending-job:<scope>` | pending proposals | proposal id | field TTL: 45 days (workstation, curator), 7 days (job) |
| `brain-deny[:<scope>]` | denies | identifier | `wrong`, `purged`: none; `tombstone`: 30 days; `capacity`: 90 days |
| `brain-rev` | one revision counter for each scope, and `purged_at` | scope | none |
| `brain-limits:ws:*`, `brain-limits:job:*` | the windows of `limits` | `LIMITER/...` | window TTL |

An entry is one JSON object, with the fields of decision 2 of #9643. A pending record holds `schema`, `id`, `identifier`, `rev`, `op`, `kind`, `title`, `body`, `scope`, `author` (the client), `created_at`, `sources`, `origin_class`, `provenance`, `gate_private`, `marks` and, for a job, `topic` and `variants`. The identifier of a workstation note is `h16(client, harness, origin key)`. The identifier of a job topic is `h16("jobs", scope, kind, topic key)`. `rev` is the sha256 of the normalized body. The proposal id is `h16(scope, identifier, rev)`. A workstation identifier holds no scope.

The answer `known:<state>` names the lifecycle state of the rev: `pending`, `accepted` (an entry in the state `active`), `stale`, `retired` or `superseded`. The acceptance criteria write `known:accepted` for an active entry, so the answer keeps that name.

### 3. The check order of `propose`

The order is the one of decision 4 of #9643: caller, schema, origin rights, gate, deny, dedupe, caps, fill guard, version guard, write, one log line. The library sets the origin class and the client from a `Caller` value, never from the request. A refusal is a `ProposeResult` with `status` `refused` and a `rule`: `schema`, `rights`, a rule label of the gate (`secret`, `email`, ...), `deny:<reason>`, `cap:<reason>`, `store full` or `version`. Each result and each log line holds ids and rule names only.

The gate (`gate_text`, #9687) runs over the title, the body, the sources and the topic key. A refusal of the gate is the rule of the refusal. A private finding sets `gate_private`, and each new entry starts private and `pending_review`. A mark (`injection`, `action`, `security`) goes to the record, and a marked entry stays out of each digest.

### 4. Caps, fill guard and version guard

The caps are 21 settings `roadmap.brain.*`. Each one has the default of the budget in decision 4 of #9643, and a ceiling equal to that default, so a setting lowers a cap and never raises it (the pattern of `roadmap.brain.daily_cap_usd`, `src/devops_cli/config/settings.py:2037-2042`). Rates use `limits` `MovingWindowRateLimiter` over `RedisStorage` with the prefixes `brain-limits:ws` and `brain-limits:job` on the pool of the client. Counts use `HLEN`. Bytes use one pipeline of `MEMORY USAGE <key> SAMPLES 0` over the kinds and scopes of `service.repos` plus the owner scope, and over the scope of the write.

One `INFO` call gives `used_memory`, `maxmemory` and the version. The fill guard answers `store full` at 0.70 or more. The version guard refuses below 9.0, and reads `valkey_version` first (see Feasibility in the proposal).

### 5. The writer function

`write_entries(scope, writes)` is the one writer of durable entries. For each proposal it calls `watch_and_run` over the entries hash of the scope (and the old scope hash on a scope change) and the pending hash. The transaction does `HSET` of the entry field, which keeps the field with no TTL and merges the new known fields over the old record, so an unknown field stays, and `HDEL` of the proposal field. A scope change adds `HDEL` of the old hash in the same transaction. When the pending field is gone, the writer skips the write. After the batch of a scope it runs one `HINCRBY brain-rev <scope> 1`. A lost `WATCH` race repeats the proposal at most 3 times, then raises `BrainStoreError`. Count and byte caps of the entries hash are measured in the same call, and a proposal that does not fit gives the outcome `refused_cap`, so the accept step can retire non-decision entries and try again (#9640).

The accept step (`accept_proposals`) is the only caller of `write_entries`, `record_deny` and `lift_deny`. A test scans the source tree for these calls. This change applies the ops `add` and `update`. The other ops (`tombstone`, the feedback ops and the curator ops) pass `propose` and wait in the pending hash for the review verdicts of #9640, which apply them in the same accept step. No curator op retires, supersedes or merges a decision entry: `propose` refuses it with the rule `decision`, and `write_entries` raises for it.

### 6. Lifecycle expiry and the canary

`expire_entries(client, scope, now, max_changes)` is the lifecycle expiry of the hygiene pass: an entry with `state` `stale` and `invalid_at` older than 60 days becomes `retired`, and an entry with `state` `retired` and `updated_at` older than 30 days is deleted. It skips a decision entry, a field that starts with `_` and a record of a schema that this release does not read. It is no content write, as a field TTL is none. It is the one exception to the single writer, and it runs in the repair step. `_merge_insights_by_jaccard` reports, from the link sets of the active entries that are not decisions, the groups whose Jaccard similarity is 0.5 or more, and it writes nothing. `write_canary` sets the field `_canary` of the owner-scope hash with the schema and the time.

### 7. Links

`check_links` runs at accept, before the writer. A `url:` link of a job entry gets `checked: false` and no request. For another origin, a `url:` link to a host of `roadmap.brain.url_hosts` gets one `HEAD` through `devops_cli.http.entry.http_client` at the level `public`, with no automatic redirect. A redirect to the same host is followed up to 3 hops, and a redirect to another host is refused with `checked: false`. A host outside the list gets no request. Links of the types `gh:`, `adr:` and `path:` are stored as they are (their resolution belongs to the review of #9640).

### 8. ACL

The template has 7 lines, in this order: `default`, `brain`, `brainmcp`, `agent`, `metrics`, `router`, `sweep`. Key patterns cannot negate, so each kind has its own pattern. `brain` keeps `~roadmap:v1:brain-*` and gets `+info +bgsave +bgrewriteaof`. `brainmcp` is new. `sweep` and `agent` read the old kinds, and `router` writes them. The ACL scenarios pin the categories against Valkey 9.2.2 (`MEMORY USAGE` in `@read`, `INFO` outside `+@read`). The recorded replies come from a real server, because fakeredis does not apply selectors (`tests/support/valkey_acl_scenarios.py:3-6`).

### 9. Tests and recordings

The fake answers `INFO` and `MEMORY USAGE`, and keeps the field TTL on `HSETEX ... KEEPTTL`, in `tests/support/fakes/valkey.py`. The 4 contract scenarios and the new ACL scenarios are recorded from the official image `valkey/valkey:9.2.2`, run as a local container on a loopback port: a new, empty server with no persistence, as the docstring of `tests/support/valkey_recording.py` asks. The docstring gets this third way: it needs no cluster and no package.

## Rejected alternatives

- **One key for each entry with a TTL.** It expires durable entries and breaks the count and byte cap of a hash. Evidence: `_hash_write` sets `EXPIRE` of 3,888,000 s on each key (`brain_proposals.py:125-130`, `src/devops_cli/config/constants.py:3190`).
- **Keep the proposal hash with `EXPIRE`.** It keeps one key for each proposal, so `HLEN` counts no pending proposals, and the 45-day expiry also hits the accepted insight (`brain_proposals.py:325-327`).
- **Read `redis_version` for the version guard.** Valkey 9.2.2 answers `redis_version:7.2.4` (probe in the proposal), so every real store would refuse each write.
- **No version guard.** `HSETEX` is new in Valkey 9.0. An older server answers `unknown command`, and the writer would fail with a reply error that hides the cause.
- **A Lua script for the writer.** It needs `+@scripting` for each writer and no fake runs it: the contract suite lists Lua as not recorded, because fakeredis drops the optional `lupa` extra on Python 3.15 (`tests/valkey/test_valkey_contract.py`, docstring).
- **The single-key `ValkeyClient.watch_and_write` for the writer.** It watches one key and reads one field (`src/devops_cli/valkey/client.py:411-428`). A scope change must watch 2 entries hashes and the pending hash.
- **Use the commands of `ValkeyCacheTier` in `propose`.** The tier turns each failure into `None` (`cache.py:218-232`), and a failed write must raise.
- **Soft caps only.** No bound on brain writes: a full store refuses coordination writes too (`maxmemory 128mb`, `noeviction` in `k8s/devops/valkey-roadmap/valkey.conf`).
- **Route the lifecycle expiry through curator proposals.** A retire would wait for the next accept run, and the scenario "stale for 61 days becomes retired" could not run in one pass. The expiry changes a lifecycle state by age only, and it skips decision entries.
- **Split the code and the ACL into two pull requests.** The ACL and the code share the Secret table and the tests (`tests/support/valkey_acl_scenarios.py` renders the template that the contract test reads), and a split would leave a window in which the code writes keys that no user may write.
- **Record the contracts from the Debian package.** The host has no `valkey-server` and no package list (`apt-cache policy valkey-server` prints nothing). The official image of the same version runs here (`docker pull docker.io/valkey/valkey:9.2.2`).
- **A shared `brain` user for the brain server.** It gives no least privilege: `brain` reads and writes every kind (`cluster_secrets.py:96`). The server needs `brain-pending-ws*` and `brain-limits:ws:*` writes only.

## Open questions

- The count of live `brain-insight` keys is unverified here, because it needs a pod in the cluster. The step before the merge counts them (group 8 of `tasks.md`).
- The second-agent read of the plan of `push-secrets` is a person-free step under `SECURITY.md` (Agent Steps). The push itself waits for that read.
