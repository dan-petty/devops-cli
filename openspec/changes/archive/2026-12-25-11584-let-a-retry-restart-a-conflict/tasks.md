# Tasks

## 1. Retry restarts an ended fix-conflict unit

Kind: behavior.

- [x] 1.1 Add failing tests in `tests/roadmap/test_roadmap_stop_clear.py` and `tests/roadmap/test_roadmap_watch_row.py`. In `test_roadmap_stop_clear.py`, `implement: retry` restarts an ended fix-conflict unit with outcome `failed` and class `provider`, and with outcome `none` and class `oom`, while a resolved unit (`resolved` or `no_conflict`) stays unchanged. In `test_roadmap_watch_row.py`, a delivery draft with a merge conflict and one failed required check, a fix-conflict unit ended with a non-lost class, and one `implement: retry`: two watch row rounds create one new fix-conflict Job for the same head and do not stop the item again; when that restarted Job then ends with no result line and its pod is OOMKilled, the next watch row round sets the item to `Blocked` with the class `oom`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stop_clear.py tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 Change `restart_marks` in `src/devops_cli/roadmap/steps/fix_checks.py` to also restart each `FixConflictRecordKey.UNITS` unit whose outcome did not resolve, with `UnitRecord.restarted`, and to keep a resolved unit. Add a public predicate beside `_CONFLICT_RESOLVED_RESULTS` in `src/devops_cli/roadmap/fix_checks_row.py` and use it in `conflict_units_ended` and `restart_marks`. Widen the `restart_marks` return type for both key enums, import `FixConflictRecordKey` in `steps/fix_checks.py`, and update the `restart_marks` and `stop_clear.py` module docstrings
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stop_clear.py tests/roadmap/test_roadmap_watch_row.py`

## 2. Conflict end reads the unit record

Kind: behavior.

- [x] 2.1 Add failing tests in `tests/roadmap/test_roadmap_fix_checks_row.py` for `conflict_unit_ended`: with `fix_conflict.key` equal to `<base commit>:<head>`, `fix_conflict.result` equal to `failed`, and a non-resolved unit record for `<pull>:<base>:<head>`, it returns true; with `fix_conflict.key` equal to `<base>:<head>` or `<base commit>:<head>`, `fix_conflict.result` equal to `failed`, and a resolved unit record, it returns false; with no unit record and only `fix_conflict.key` and `fix_conflict.result`, it returns false for both base values
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_fix_checks_row.py`
- [x] 2.2 Make `conflict_unit_ended` in `src/devops_cli/roadmap/fix_checks_row.py` return only `conflict_units_ended(record.get(FixConflictRecordKey.UNITS), pull, base, head, extra)`, delete `_CONFLICT_ENDED_RESULTS`, update the module text and `FixConflictRecordKey` docstring in `src/devops_cli/roadmap/stores/store.py` to name `<base commit>:<head>`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_fix_checks_row.py`

## 3. Documents and ADR

Kind: other.

- [x] 3.1 Update `docs/ROADMAP_WORKFLOW.md` (the `retry` rule) and `docs/CLUSTER.md` (the **Fix-checks Jobs** paragraph) so a retry also restarts ended fix-conflict units, a conflict end reads `fix_conflict.units`, and a draft with a conflict and a failed check gets a new fix-conflict Job; update the module text of `src/devops_cli/roadmap/watch_row.py` and `src/devops_cli/roadmap/fix_checks_row.py` to say the same
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Update the marker row of `docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md` to say `fix_conflict.key` is `<base commit>:<head>`, and add a 2026-12-25 Status History line that the watch row decides an ended conflict unit from `fix_conflict.units` and `implement: retry` restarts an ended conflict unit
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_adr_records.py`

## Workflow follow-up

- Pending an agent: after the release, run `kubectl -n devops get jobs -l app.kubernetes.io/component=roadmap-fix-conflict -o custom-columns=NAME:.metadata.name,STATUS:.status.conditions[0].type` and confirm that a retried conflict unit of a head with a failed check has a Job whose name ends `#2`, and that the item is Blocked after the second end with the class of the last round. Post the command output and each exception in one comment on #11584.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
