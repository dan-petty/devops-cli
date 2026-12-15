# Design

## Decisions
- Store `<job>.attempts` in the same issue-body record block as `<job>.job` and increment it atomically during `check_out`, resetting to `"0"` in `end_write_check_in` when the result is in `SUCCESS_RESULTS`.
- Omit `attempt` from result log lines when a run was not checked out (`known=False`) so person-started runs do not corrupt automated attempt distributions.
- Keep `attempt` on row-retry logs while exposing dedicated `fix_checks_attempt` and `fix_conflict_attempt` fields for `FIRST_PASS` grading, and remove the unused `extensions` limit from `IMPLEMENT`.

## Rejected alternatives
- Reconstructing attempt counts from Loki log history: rejected because log retention is finite and checkout records already hold the authoritative per-item job state.
