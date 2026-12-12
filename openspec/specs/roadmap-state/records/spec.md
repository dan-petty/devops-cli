# roadmap-state/records Specification

## Purpose

Valkey-backed roadmap schedule, intake, release, and failure stores under `roadmap:v1:<kind>:<owner>/<name>`, their ADR 0047 cache-fallback and coordination fail-closed behavior, and removal of due marks and legacy file helpers (#4565).

## Requirements

### Requirement: Cache-key stores for schedules, intake records, and release ledgers
`ScheduleStore` (`roadmap:v1:sched:<owner>/<name>`), `IntakeRecordStore` (`roadmap:v1:intake:<owner>/<name>`), and `ReleaseLedgerStore` (`roadmap:v1:release:<owner>/<name>`) SHALL store per-repository state in `valkey-roadmap` without reading or writing local files while Valkey answers, SHALL fall back to local files on `ValkeyError`, and SHALL use local files when `roadmap.state.url` is unset (#4565).

#### Scenario: Cache stores isolate concurrent writes and fall back on Valkey errors
- **WHEN** two writers update different schedule rows, intake records replay unplaced entries with zero model calls, release ledgers prune tags older than 90 days via `HDEL`, or Valkey raises `ValkeyConnectionError`
- **THEN** concurrent schedule updates preserve both rows, unplaced intake entries place without a model call, expired release tags are deleted, and cache stores fall back to local files on outage

### Requirement: Coordination-key store for failure and consecutive-failure ledgers
`FailureLedger` and `ConsecutiveFailures` SHALL store per-entry counts (`HINCRBY`), input digests, failure causes, retry timestamps, and the `consecutive` field in `roadmap:v1:failures:<owner>/<name>`, SHALL clear only the succeeded entry via `HDEL`, and SHALL fail closed with `SharedStateUnavailableError` (exit 75) without writing local files on `ValkeyError` (#4565).

#### Scenario: Failure store keeps entries independent and fails closed
- **WHEN** two items record failures in `roadmap:v1:failures:<owner>/<name>` and one succeeds, or Valkey becomes unreachable
- **THEN** only the succeeded item's fields are deleted, the other item keeps its count and digest, and an unreachable Valkey raises `SharedStateUnavailableError` with exit code 75

### Requirement: No due marks or legacy file helpers in roadmap.run
`devops_cli.roadmap.run` SHALL NOT define `_SCHEDULE_LOCK`, `_read_schedule`, `_write_schedule`, `read_intake_record`, `_write_intake_record`, or `_stamp_stage_due`, and SHALL NOT write `roadmap:v1:due:*` keys or `refine_due`/`stage_due` schedule fields (#4565).

#### Scenario: Legacy helpers and due marks are absent
- **WHEN** `devops_cli.roadmap.run` is inspected and rounds complete
- **THEN** none of the legacy helper attributes exist and no `refine_due`, `stage_due`, or `roadmap:v1:due:*` key is written
