# Tasks

## 1. The accept step repeats the checks of propose

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_gate.py`. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_pending.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `tests/roadmap/test_brain_pending.py`, `tests/roadmap/test_brain_store.py`, `tests/commands/test_brain_notes.py`.

- [x] 1.1 Add the tests: each limit in a waiting record and in a request, a secret in each field that the writer copies, a mark that the record leaves out, the ops on an entry, the ops that the step does not decide, and a note whose repository is gone. Then check the request of each waiting record with the function of `propose`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_pending.py`
- [x] 1.2 Add the test of half of a surrogate pair in each text of a request, with a whole pair beside it. Then refuse it with the rule `text`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_pending.py`
- [x] 1.3 The checks take the record of each writer: the workstation, the curator, a job and the first release.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_brain_records.py tests/roadmap/test_brain_verdicts.py tests/roadmap/test_brain_tombstones.py`
- [x] 1.4 The description of `devops_cli_brain_proposals_total` says what `refused_gate` counts.
  - Verification: `$ uv run devops docs check`
