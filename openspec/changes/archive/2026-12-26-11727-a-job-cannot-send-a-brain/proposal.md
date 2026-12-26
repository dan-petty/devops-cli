# A job cannot send a brain proposal as sweep

## Why

A proposal with origin `job` reads Valkey keys that the ACL user `sweep` may not read, so `valkey-roadmap` refuses the read with `NOPERM`, `propose` raises `BrainStoreError`, and no proposal arrives (#11727). A job run also needs 1 lesson and 5 `wrong` flags, but `roadmap.brain.job_per_run` is 1 with a ceiling of 1 and counts a `wrong` flag as a proposal. No job calls `propose` today: #9695 (open) is the first caller.

## What Changes

- `propose` with origin `job` reads only the keys that `sweep` holds: its own pending hash `roadmap:v1:brain-pending-job*`, the deny hash and the job digest. It reads no `roadmap:v1:brain-entries*`, `roadmap:v1:brain-pending-ws*` or `roadmap:v1:brain-pending-curator*` key, and it measures only the hashes of that set. `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` does not change: `sweep` gains no read selector on `brain-entries*`.
- A job `known` answer comes from the job's own pending hash only. A job proposal no longer answers `known:<state>` from a durable entry, because it reads no entry hash.
- The `wrong` flags of one job run get their own moving window, the setting `roadmap.brain.job_wrong_per_run` (default 5, ceiling 5), apart from the one lesson proposal of the run (`roadmap.brain.job_per_run`). Both windows keep the limits prefix `roadmap:v1:brain-limits:job:`.
- `tests/roadmap/test_brain_store.py` gets a unit test that fails when any key of a job `propose` is outside the selectors of `sweep`, and `tests/support/valkey_acl_scenarios.py` gets the scenario `sweep_sends_a_job_proposal`, recorded again on a real `valkey-server` 9.2.2.

The change alters what `propose` does, one setting and the ACL contract, so it has a spec delta. It fits one pull request.

## Capabilities

### Modified Capabilities

- `project-brain/proposals`: the keys that a job proposal reads, the `known` answer of a job proposal, and the per-run cap of the `wrong` flags.
- `project-brain/durable-entries`: the hashes that the byte caps measure for a job proposal.
- `roadmap-state/store`: `sweep` sends a job proposal and 5 `wrong` flags on the recorded replies of a real `valkey-server` with no `NOPERM`.

## Impact

- `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`.
- `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`, which `devops docs generate` writes.
- `tests/roadmap/test_brain_store.py`, `tests/config/test_roadmap_brain_caps.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`.
- `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` does not change, so no Secret push is needed.

## Feasibility

- **The premise holds.** On 2026-12-26, on this checkout of `origin/main` `8ff42b37f`, a probe ran `propose` for one job lesson and one job `wrong` flag on the in-memory Valkey of `tests/support/fakes/valkey.py`, recorded every command that the client, its pipelines and its `limits` windows sent, and matched each key against the `sweep` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`. The probe gave these 6 keys outside the selectors of `sweep`: `roadmap:v1:brain-entries`, `roadmap:v1:brain-entries:acme/widgets`, `roadmap:v1:brain-pending-curator`, `roadmap:v1:brain-pending-curator:acme/widgets`, `roadmap:v1:brain-pending-ws`, `roadmap:v1:brain-pending-ws:acme/widgets`. The second call, the `wrong` flag after the lesson in the same run, gave `refused_cap:rate`.
- **A real server is reachable from the checkout.** `valkey-server` 9.2.2 runs on `127.0.0.1` without root and without Docker: its Debian packages are public HTTPS files (`valkey-tools_9.2.2-1_amd64.deb`, `valkey-server_9.2.2-1_amd64.deb`, `libjemalloc2_5.3.1-2_amd64.deb`, `liblzf1_3.6-4+b4_amd64.deb`), extracted with `dpkg-deb -x`. On 2026-12-26 the record command `uv run pytest -m record tests/security/test_scanner_record.py -k "valkey and acl"` against that server rewrote `tests/fixtures/valkey/recorded_acl_exchanges.json` with the same template SHA-256, and `tests/valkey/test_roadmap_state_acl_contract.py` passed 20 tests. The diff was the `TIME` exchange and the `INFO` text of the host.
- **Premise verdict:** holds

## Existing Tool Considered

The alternatives check in the body of #11727 records the verdict `none`, with no tool: no open, maintained tool or library covers the ACL selectors of this project's own Valkey users or the per-run cap of its own `limits` windows. The change adds no external dependency. It uses `limits` (`MovingWindowRateLimiter` and `RedisStorage`), which the brain store already uses, for the new window.

The change deletes no internal code.
