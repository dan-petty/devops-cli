# Proposal: Durable brain entries with caps, ACL and one writer (#9691)

## Why

The owner decided on 2026-12-13 that hosted cluster stores hold the brain, that local agents and jobs share it, and that agents add local memories to it (#9643, ADR 0072). Durable entries in `valkey-roadmap` are its base (#9691, tracker #4624). At HEAD the brain cannot keep one:

- **Every brain key expires.** `_hash_write` sets a 45-day `EXPIRE` on each proposal and on the accepted insight (`src/devops_cli/roadmap/brain_proposals.py:125-130`, `:325-327`).
- **No dedupe across sends.** `_proposal_id` hashes the scope, the author, `created_at` and the title (`brain_proposals.py:173-179`). The author is `getpass.getuser()` (`src/devops_cli/commands/brain.py:139`).
- **Silent misses.** `propose_entry` gives `None` with no error when the store does not answer (`brain_proposals.py:256-285`).
- **One secret rule.** `_secret_refusal` checks only `mask_secrets` (`brain_proposals.py:236-243`), while the gate of #9687 (`src/devops_cli/roadmap/brain_gate.py`) holds the full text rules and has no caller in a write path.
- **No bound.** No cap limits brain writes. The store has `maxmemory 128mb` and `noeviction` (`k8s/devops/valkey-roadmap/valkey.conf`), so a full store refuses coordination writes too.
- **Wide ACL.** `agent` and `sweep` read `roadmap:v1:brain-*`, and `router` writes it (`src/devops_cli/k8s/cluster_secrets.py:96-107`). They would read every private entry.
- **Untrue index spec.** The requirement "The roadmap Service pod sends the user brain" (`openspec/specs/project-brain/index/spec.md:217`) and the comment at `cluster_secrets.py:632-633` name the key `brain`. The Deployment reads the key `router` (`k8s/devops/roadmap-service/deployment.yaml:139-145`) and the ConfigMap names `router` (`k8s/devops/configmap.yaml:201`).
- **Old hygiene.** `_delete_stale_keys` and `_merge_insights_by_jaccard` read `brain-insight` keys (`src/devops_cli/roadmap/brain_upkeep.py:230-257`, `:397-413`).

## What Changes

- Add `src/devops_cli/roadmap/brain_store.py`, the adapter module of ADR 0072. It holds `propose` (the one proposal function), the writer function `write_entries` (one `WATCH`/`MULTI` for each proposal), the deny and rev helpers, the link checks, the lifecycle expiry of entries and the canary of the owner scope.
- Rewrite `brain_proposals.py` around the pending hashes `brain-pending-ws[:<scope>]` and `brain-pending-curator[:<scope>]` and the durable hashes `brain-entries[:<owner>/<name>]`. The accept step is the only caller of the writer function. The 45-day `EXPIRE`, the `created_at` term of the proposal id, `getpass.getuser()` as the author and the fail-soft `None` are deleted.
- Add 21 hard caps and the entry and variant sizes as settings `roadmap.brain.*` (ADR 0048): rates through `limits` `RedisStorage`, counts through `HLEN`, bytes through `MEMORY USAGE <key> SAMPLES 0` in one pipeline, and the total of 16 MiB. Add the fill guard at 0.70 of `maxmemory` and the version guard for Valkey 9.0.
- Rewrite `_delete_stale_keys` and `_merge_insights_by_jaccard` on the validity fields. Add the repair step that writes the `_canary` field of `brain-entries`.
- `devops brain add` and `devops brain update` call `propose` as the client `ws-1`. They take no `--author` option, and the repository must be in `service.repos`.
- Change the ACL of `valkey-roadmap` to 7 users: `brain`, the new `brainmcp`, `agent`, `metrics`, `router` and `sweep`, each with the key kinds of its role. The Secret table gets the generated key `brainmcp`.
- Add `ValkeyClient.watch_and_run` (a `WATCH` over several keys), the `INFO` and `MEMORY USAGE` answers of the Valkey fake, and 4 contract scenarios. Record both Valkey contracts again from a new server of Valkey 9.2.2.
- Make the documents true: the term `durable entry` in `CONTEXT.md`, the Users bullet of `docs/CLUSTER.md` as the ACL table, `k8s/README.md`, `cluster_secrets.py` comments, the `brain_proposals.py` docstring, and the generated `docs/CONFIGURATION.md`, `docs/ENV_VARS.md` and `docs/commands/brain.md`.
- Add the steps before the merge: the plan, the second-agent read and the push of Secret `devops/valkey-roadmap-auth`, and the live count of `brain-insight` keys.

The change alters what a consumer observes (a command option, a key layout, an ACL and settings), so it carries spec deltas.

## Capabilities

### New Capabilities
- `project-brain/durable-entries`

### Modified Capabilities
- `project-brain/proposals`
- `project-brain/index`
- `roadmap-state/store`

## Impact

- Code: `src/devops_cli/roadmap/{brain_store,brain_proposals,brain_upkeep}.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/valkey/{client,cache}.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/config/{settings,defaults}.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/roadmap/test_brain_store.py` (new), `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_roadmap_brain_daily.py`, `tests/commands/test_brain_commands.py`, `tests/valkey/`, `tests/support/`, `tests/k8s/test_cluster_secret_plan.py`, `tests/config/`.
- Live: the Secret `devops/valkey-roadmap-auth` gets the key `brainmcp` and a new `users.acl` before the merge. Old code reads and writes only the old kinds, which the new ACL keeps, so the rollout order is safe.
- No other change request: #9640, #9692 and #9701 depend on this change and read the module `brain_store.py`.

## Feasibility

The premise holds, with one correction. Each claim below has its proof.

- The 45-day expiry, the id hash and the fail-soft write are at the lines above (`sed -n 125,130p src/devops_cli/roadmap/brain_proposals.py`).
- `accept_proposals` has no caller: `rg -n "accept_proposals" src` prints only its definition, its docstring line and its `__all__` entry. `propose_entry` has 2 callers, both in `src/devops_cli/commands/brain.py` (lines 180 and 211).
- The old ACL has 5 `roadmap:v1:brain-*` patterns in `cluster_secrets.py` (`rg -c 'roadmap:v1:brain-\*' src/devops_cli/k8s/cluster_secrets.py` prints 5, with one in a comment).
- Valkey 9.2.2 (the official image `valkey/valkey:9.2.2`, started on a loopback port with `--maxmemory 128mb --maxmemory-policy noeviction`) answers the commands that the design needs: `HSETEX h FNX EX 100 FIELDS 1 f v` gives 1, the same call with another value gives 0, `HSETEX h KEEPTTL FIELDS 1 f v3` gives 1 and `HTTL` still gives 100, `MEMORY USAGE h SAMPLES 0` gives 56, and the same command on a missing key gives nil.
- **The correction.** The refined design reads `redis_version` for the version guard. Valkey 9.2.2 answers `redis_version:7.2.4` and `valkey_version:9.2.2` in `INFO server` (`valkey-py` `info("server")` on the same server). A guard on `redis_version` below 9.0 would refuse every write on a real store. The guard reads `valkey_version`, and reads `redis_version` only when the server gives no `valkey_version`. The INFO test cases give `redis_version` 8.1.0 with no `valkey_version`, as the acceptance criteria say, and one case pins the real pair. This is the cause fix of the premise, not an added layer.
- fakeredis 2.41.0 answers `HSETEX ... FNX EX`, but it loses the field TTL after `HSETEX ... KEEPTTL` (`HPTTL` gives -1 where Valkey keeps 100), and it answers no `MEMORY USAGE` and no `INFO`. The contract scenarios of this change record the difference, and the fake gets the fix and the two answers.
- The set of old kinds is the 9 kinds of the issue. `rg -n "brain-(item|tool|ref|sync|events|proposal|insight|judged|run)" src` shows the readers that keep working under the new ACL. The count of live `brain-insight` keys is unverified here, because it needs a pod in the cluster. The step before the merge counts them (`tasks.md`, group 8), and a count above 0 is copied through the writer function.

The change fits one pull request: the code, the tests, the specs and the documents share the Secret table, the tests and the same files (the rejected split is in `design.md`).

## Existing Tool Considered

Valkey 9.2 covers the storage: hashes, `HSETEX` field expiry, `HLEN`, `MEMORY USAGE` and ACL selectors. `limits[valkey]` 5.8.0 (`RedisStorage`, `src/devops_cli/roadmap/shared_state.py:236-241`) covers the rate caps. The gate of #9687 covers the text checks. The alternatives check of 2026-12-13 found no open tool that gives one writer with origin rights, deny reasons and dedupe over the project key forms (mem0, Letta, Zep and others keep their own store and need their own RAM). The change builds these parts. Cost: about 2 M tokens and 1.5 agent-days to build, plus about 0.3 M tokens a quarter to keep (the Valkey contract records and the ACL table follow each Valkey release).

Code that the change deletes: the 45-day `EXPIRE` of the proposal and insight hashes, the `created_at` term of `_proposal_id`, `getpass.getuser()` as the author, the fail-soft `None` of `propose_entry`, the keys `brain-proposal` and `brain-insight` as written kinds, the old forms of `_delete_stale_keys` and `_merge_insights_by_jaccard`, `CONST_ROADMAP_BRAIN_DECLINED_RETENTION_DAYS`, and the `--author` option of `devops brain add` and `devops brain update`.
