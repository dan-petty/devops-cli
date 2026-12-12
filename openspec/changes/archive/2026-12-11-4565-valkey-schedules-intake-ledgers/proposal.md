# Proposal: Keep Schedules, Intake, and Ledgers in Valkey (#4565)

## Why

The roadmap Service kept per-repository schedules (`schedule.json`), intake records (`intake.json`), release ledgers (`release_comments.json`), and failure ledgers (`service-failures.json`, `service-consecutive-failures.json`) in files on a ReadWriteOnce PVC. Separate unit pods cannot share those files.

## What Changes

- Add Valkey-backed stores in `src/devops_cli/roadmap/state_stores.py` keyed under `roadmap:v1:<kind>:<owner>/<name>` (`sched`, `intake`, `release`, `failures`) using `RepoRef.valkey_key`.
- Classify `sched`, `intake`, and `release` as cache keys (fallback to local file on `ValkeyError`, never read/write local files while Valkey answers) and `failures` as a coordination key (fail closed with `SharedStateUnavailableError`, exit 75, on `ValkeyError`; local file when `roadmap.state.url` is unset).
- Store pending placements and a `placed` flag in `IntakeRecord` so a run interrupted before placing replays placements before calling the model.
- Prune release ledger tags older than 90 days via `HDEL` in the same write and keep marker checks before posting.
- Remove due marks (`refine_due`, `stage_due`) and old file helpers (`_SCHEDULE_LOCK`, `_read_schedule`, `_write_schedule`, `read_intake_record`, `_write_intake_record`, `_stamp_stage_due`) from `src/devops_cli/roadmap/run.py`.
- Add per-kind ACL patterns (`~roadmap:v1:sched:*`, `~roadmap:v1:intake:*`, `~roadmap:v1:release:*`, `~roadmap:v1:failures:*` for `router`; `~roadmap:v1:intake:*`, `~roadmap:v1:failures:*` for `sweep`) in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` and rotate `devops/valkey-roadmap-auth` (`users.acl`) on the cluster before merge.

## Existing Tool Considered

`valkey-py` (already in use via `ValkeyClient`) provides `HSET`, `HGETALL`, `HDEL`, `HINCRBY`, `SET`, and `GET`. No new dependency is added.
