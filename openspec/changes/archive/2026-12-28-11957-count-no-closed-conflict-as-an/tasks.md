# Tasks

## 1. Conflict gauge counts active pairs

- [x] 1.1 Add failing tests in `tests/roadmap/test_brain_state_metrics.py` for `devops_cli_brain_conflicts_open`: two active entries with reciprocal `conflict_with` give 2; each of `stale`, `retire`, `supersede` and tombstone of one entry gives 0 for its kind; a `restore` gives 2 with both `conflict_with` labels intact; a conflict with one active peer and one ended peer gives 1; an active entry of a kind with no `conflict_with` gives 0 for its kind. Use the in-memory Valkey fixture and seed the records in the fake store.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_state_metrics.py`
- [x] 1.2 Change `_entry_samples` in `src/devops_cli/roadmap/brain_state_metrics.py` to build the set of active identifiers of each scope, count an active entry only when `conflict_with` names at least one active identifier of that scope, and emit a `BRAIN_CONFLICTS_OPEN` sample of 0 for each kind seen in the cycle with no active pair. Do not change `conflict_with` records or the lifecycle.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_state_metrics.py`

## 2. Instrument text

- [x] 2.1 Add a failing test in `tests/telemetry/test_telemetry_instruments.py` that reads `BRAIN_CONFLICTS_OPEN.description` and asserts that it states the active-peer rule: an active entry counts only when `conflict_with` names at least one active entry.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py`
- [x] 2.2 Update the description of `BRAIN_CONFLICTS_OPEN` in `src/devops_cli/telemetry/instruments.py` to state that the gauge counts active brain entries with at least one active entry in `conflict_with`, by kind.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py`

## 3. Documentation

- [x] 3.1 Regenerate `docs/TELEMETRY.md` with `uv run devops docs generate` so its `devops_cli_brain_conflicts_open` row holds the new description.
  Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_brain_state_metrics.py tests/telemetry/test_telemetry_instruments.py` on `origin/main` and post in one comment on #11957 the result of both files and the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
