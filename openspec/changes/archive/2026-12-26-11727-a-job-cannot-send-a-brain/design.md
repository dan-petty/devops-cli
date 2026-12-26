# Design

## Context

See `proposal.md` - Why for the defect and the probe of 2026-12-26. These are the facts of the code that the design rests on, all read in the checkout of `origin/main` `8ff42b37f`.

- The selectors of `sweep` are on lines 122 to 130 of `src/devops_cli/k8s/cluster_secrets.py`: `~roadmap:v1:brain-pending-job*`, `~roadmap:v1:brain-limits:job:*`, `%R~roadmap:v1:brain-jobdigest*`, `%R~roadmap:v1:brain-deny*` and the 9 old kinds with `%R~`. `sweep` holds no selector on `brain-entries*`, `brain-pending-ws*` or `brain-pending-curator*`, and it holds `+@all -@dangerous +info +rename`, so `MEMORY USAGE`, `HGET`, `HEXISTS`, `HLEN`, `HSETEX` and the `limits` scripts are allowed on the keys that its selectors match.
- `_known` (`src/devops_cli/roadmap/brain_store.py:461`) reads `HEXISTS` on the 3 pending hashes and `HGET` on the entries hash. `_measure` (`brain_store.py:549`) reads `MEMORY USAGE` of the entries hash, the 3 pending hashes, the deny hash and the job digest hash of each scope. `_check_caps` (`brain_store.py:644`) calls `_measure(client, known_scopes())`.
- `_windows` (`brain_store.py:571`) gives a job 2 windows: `(caller.scope.casefold(),)` with `job_per_day` and `("run", caller.run)` with `job_per_run`, both under `service_key("brain-limits:job")`. `RedisStorage.prefixed_key` (`limits/storage/redis.py:171`) joins the prefix and the item key with `:`, so the keys of the probe were `roadmap:v1:brain-limits:job:LIMITER/acme/widgets/10/1/day` and `roadmap:v1:brain-limits:job:LIMITER/run/run-1/1/1/day`, which match `~roadmap:v1:brain-limits:job:*`.
- `DEFAULT_ROADMAP_BRAIN_JOB_PER_RUN` is 1 (`src/devops_cli/config/defaults.py:1190`) and `_brain_cap` (`src/devops_cli/config/settings.py:2130`) puts the ceiling of each hard cap at its default.
- `_job_topic` (`brain_store.py:505`) already answers a job proposal from the job pending hash by topic. `_check_deny` (`brain_store.py:447`) reads the deny hash. `_check_decision_ops` and `_check_confirm` read the entries hash only for a curator op of `DECISION_PROTECTED_OPS` and for a workstation `confirm`, so a job proposal never reaches them.

## Goals / Non-Goals

**Goals:**

- A `propose` with origin `job` sends no command on a key outside the selectors of `sweep`, and it fails a test when a later change adds one.
- One job run sends 1 lesson and 5 `wrong` flags under the default settings, and a 6th `wrong` flag gets `refused_cap` with the rule `rate`.
- The `sweep` job flow is part of the ACL contract of `valkey-roadmap`, recorded from a real `valkey-server` 9.2.2.

**Non-Goals:**

- The ACL template does not change, and `sweep` gains no access to the entries hash.
- No job reads the brain digest or calls `propose`: that work is #9695 (open).
- No per-day window for the `wrong` flags (see Open Questions).
- The `brain` and `brainmcp` users, the acceptance step and the workstation and curator origins keep their behavior.

## Decisions

**1. The job origin gets its own read set in `_known` and `_measure`.** `_known` takes the origin and, for `GateOrigin.JOB`, sends one `HEXISTS` on `pending_key(GateOrigin.JOB, scope)` and no `HGET` on the entries hash. `_measure` takes the origin and, for `GateOrigin.JOB`, measures `pending_key(GateOrigin.JOB, scope)`, `deny_key(scope)` and, for a repository scope, `RepoRef(scope).valkey_key("brain-jobdigest")`; the entries hash and the pending hashes of the other two origins stay out. `_check_caps` measures the tuple `dict.fromkeys([scope, *known_scopes()])`, so the scope of the job itself is in the set also when `service.repos` does not list it, which the rights table permits (`_check_rights`, `brain_store.py:407`). `measure_hashes` keeps the full set for the state gauges. The read set of the job is then exactly the keys of the probe that matched the selectors of `sweep`: `roadmap:v1:brain-pending-job*`, the deny hash and the job digest hash, with `roadmap:v1:brain-limits:job:*` for the windows.

**2. The byte caps of a job are measured over the job read set.** `pending_job_scope_bytes_max` and `pending_job_bytes_max` need only `brain-pending-job*` keys, so they stay exact. The `total` cap of a job sums only the hashes that it may measure, so it is a lower bound of the brain bytes; the fill guard of `check_store` (`brain_store.py:666`, `INFO` `used_memory` of `maxmemory`) still refuses a job write at 70 % of `maxmemory`, and `sweep` reads `INFO`. A job that passes `total` on the measured hashes has no refused read, which is the point of #11727.

**3. The `wrong` flags of a run get the window `("wrong", "run", caller.run)` with the setting `roadmap.brain.job_wrong_per_run`.** The default and the ceiling of the setting are 5, by `_brain_cap`. The lesson keeps `("run", caller.run)` with `job_per_run`. Each `wrong` flag also charges the repository day window `job_per_day`, as the lesson does. Both run windows stay under the prefix `roadmap:v1:brain-limits:job:`, so the ACL template needs no change. The identifiers differ, so the two windows are two keys: `.../LIMITER/wrong/run/run-1/5/1/day` and `.../LIMITER/run/run-1/1/1/day`. `job_per_day` is 10, so 1 lesson and 5 `wrong` flags charge 6 of 10, and the 6th `wrong` flag is refused by its own run window.

**4. The ACL contract adds the scenario `sweep_sends_a_job_proposal` without a template change.** The scenario runs as `sweep`: `propose` for one job lesson of `example/app` with a fixed `now`, 5 job `wrong` flags of one run with a fixed `now`, and a `MEMORY USAGE` of the job digest hash. A fixed `now` is necessary, because the recorded command holds the JSON payload with its `created_at`, and the replay refuses a command that differs from the record by one byte. The scenario installs the roadmap state tier over `_product(client)` so that `store_client()` uses the pool of the scenario, and it resets the tier after the run.

**5. The record is made from a `valkey-server` 9.2.2 that runs from the checkout.** The record command is `tests/support/valkey_recording.py`'s: write `acl_file()` to a scratch directory as `users.acl`, start `valkey-server 9.2.2` with `--aclfile <dir>/users.acl --port 6391 --bind 127.0.0.1 --save '' --appendonly no --protected-mode no`, and run `uv run pytest -m record tests/security/test_scanner_record.py -k "valkey and acl"`. `valkey-server` 9.2.2 needs no root and no Docker: `valkey-tools_9.2.2-1_amd64.deb` holds the binary (the `valkey-server` symlink of `valkey-server_9.2.2-1_amd64.deb` points to `valkey-check-rdb` of that package and picks its role from `argv[0]`), and `libjemalloc2` and `liblzf1` come from their Debian packages, found through `LD_LIBRARY_PATH`. All 4 files are public HTTPS files under `https://deb.debian.org/debian/pool/main/`, and the probe of 2026-12-26 recorded the current 20 scenarios with this server and passed `tests/valkey/test_roadmap_state_acl_contract.py`.

## Rejected alternatives

- **Give `sweep` a read selector on `roadmap:v1:brain-entries*`.** `openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md:275` sets the boundary: "A job digest holds only text from the runs of its own repository and approved public entries. It never holds a private workstation entry or a private owner entry." An entry hash of a repository holds private workstation entries, so a job that reads it reads more than the App key reaches today.
- **Let a job skip `_measure`.** Then `pending_job_scope_bytes_max` (`256 KiB`) and `pending_job_bytes_max` (`1 MiB`) read 0, and a job could fill the pending hash until the store refused at 70 % of `maxmemory` with no byte rule. The measured set above keeps both caps and removes the refused reads.
- **Raise `roadmap.brain.job_per_run` to 6.** `_brain_cap` (`src/devops_cli/config/settings.py:2130`) makes the ceiling of a hard cap its default, and a run of 6 lessons is not the contract of #9695 (1 lesson and 5 `wrong` flags). A separate window states the contract in the name of the cap.
- **Record from the Docker image `valkey/valkey:9.2.2-alpine`.** It needs a Docker daemon and a registry pull, which the implement sandbox has not; the Debian packages of the same version need `curl`, `dpkg-deb` and `tar` only.
- **Answer a job `known` from the entries hash.** That is the refused read of #11727. The acceptance step and the curator already refuse a duplicate of a durable entry, and `_job_topic` answers a known topic of the job pending hash.

## Risks / Trade-offs

- **A job no longer gets `known:<state>` from a durable entry.** A job `wrong` flag of an accepted entry is written as a new pending proposal. → It is the contract of the job origin: a job reads no entry hash. A write of an entry with the identifier of a durable one replaces it, so the store holds no duplicate. A `wrong` flag joins no lesson of the same identifier (`_job_topic` compares the op), so the flag stays a record of its own.
- **The `total` cap of a job measures fewer hashes than before.** → `check_store` bounds the store with `INFO` for each origin, and the kind caps of the job stay exact.
- **A new record changes the `TIME` and `INFO` exchanges of the file.** → The contract test asserts the template SHA-256 and the scenario names, and reads the returned values, not the bytes of `INFO`; the plan reviewed in the diff holds only those two exchanges of host data.
- **A later change of `propose` adds a key that `sweep` may not read.** → The unit test of `project-brain/proposals` fails on it and the ACL scenario on the recorded replies would need its record again.

## Open Questions

- Should the `wrong` flags also have their own per-day window? The change keeps the shared repository day window `job_per_day` (10), which holds 1 lesson and 5 `wrong` flags with room; a second day setting waits for evidence of a job that sends more.
- Should the `total` byte cap of a job read from a job-digest size that the Service publishes? No job needs it today, and `check_store` covers the fill of the store.
