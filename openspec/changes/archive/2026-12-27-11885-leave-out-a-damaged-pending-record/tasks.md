# Tasks

## 1. The accept step leaves out a damaged record

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_store.py`. Changes: `src/devops_cli/roadmap/brain_pending.py`, `src/devops_cli/roadmap/brain_proposals.py`, `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_brain_records.py`.

- [x] 1.1 Add the tests: a record with one damaged field between two good ones for each field, a field that holds no record, a record that names another place, and a verdict that names a decision. Each test of a record between two good ones runs a plan and an accept step, and reads the counter, the store and the log. Then read the records through the strict model.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_proposals.py`
- [x] 1.2 The records of each writer and op are read as before, but one with half of a surrogate pair in its title or in a source.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_records.py tests/roadmap/test_brain_verdicts.py tests/roadmap/test_brain_tombstones.py tests/commands/test_brain_notes.py tests/commands/test_brain_memory_push.py`

## 2. A damaged record ends and is no backlog

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_state_metrics.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_brain_state_metrics.py`.

- [x] 2.1 Add the test: a plan run and an accept run over damaged fields with no end, with an earlier end and with a later one, and over a record of a newer schema. Then send `HEXPIRE` with `LT` in mode `on`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_proposals.py`
- [x] 2.2 Add the test: the count and the age of the pending proposals beside damaged records and one of a newer schema. Then read each field with `read_field`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_state_metrics.py`
- [x] 2.3 The descriptions of the two gauges say what they leave out.
  - Verification: `$ uv run devops docs check`
