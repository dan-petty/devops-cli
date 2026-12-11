# Design: Keep Schedules, Intake, and Ledgers in Valkey (#4565)

## Decisions

- **Two ADR 0047 key classes**: `sched`, `intake`, and `release` are cache keys that fall back to local files on `ValkeyError`; `failures` (including `consecutive`) is a coordination key that fails closed with `SharedStateUnavailableError` (exit 75).
- **Atomic field writes**: `ScheduleStore` uses one `HSET` per row; `FailureLedger` uses `HINCRBY` per `<row>[:<item>]` and `HDEL` only for the succeeded entry; `IntakeRecordStore` uses one `SET` of the JSON record; `ReleaseLedgerStore` uses `HSET` and `HDEL` for tags older than 90 days.
- **No due marks**: Remove `refine_due` and `stage_due` stamps per the 2026-11-13 owner decision and ADR 0049.
- **No old-file import**: While Valkey answers, old local files are neither read nor written.
- **Least-privilege ACLs**: Grant `router` and `sweep` only the patterns of the key kinds each writes, never `~roadmap:v1:*`.
