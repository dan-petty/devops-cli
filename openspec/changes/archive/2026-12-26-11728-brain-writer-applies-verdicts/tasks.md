# Tasks

## 1. The writer applies a verdict

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `tests/roadmap/test_brain_verdicts.py`, `tests/roadmap/test_brain_store.py`.

- [x] 1.1 Write the tests of each verdict: its fields, the rev that it judged, its precondition, two runs, and the privacy checks of `publish`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_verdicts.py` (the tests fail before task 1.2)
- [x] 1.2 Add the verdict ops, the names of a verdict in the request and the pending record, and the verdict path of `write_entries`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_verdicts.py tests/roadmap/test_brain_store.py`

## 2. The accept step sends a verdict to the writer

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_roadmap_brain_daily.py`.

- [x] 2.1 Decide a verdict of the curator, read the visibility of the repositories of a `publish`, and count `refused_verdict`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_proposals.py tests/roadmap/test_roadmap_brain_daily.py`

## 3. The documents

Kind: docs. Changes: `docs/TELEMETRY.md`, `SECURITY.md`, `CONTEXT.md`.

- [x] 3.1 Name the verdicts and the new outcome.
  - Verification: `$ uv run devops docs check`
