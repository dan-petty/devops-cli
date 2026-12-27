# Tasks

## 1. A verdict applies only to the text that the curator read

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_pending.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `tests/roadmap/test_brain_direct_records.py`, `tests/roadmap/test_brain_pending.py`.

- [x] 1.1 Add the tests: a new body and a new title under the judged rev beside a waiting `publish`, two records of one run, a tombstone, a record in another scope, the second entry of a pair, a run that ends early, and the deny of a full scope. Then write the made rev, leave a held text as it is, and decide the verdicts before the texts.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_direct_records.py`
- [x] 1.2 The accept step knows the texts that `propose` knows, for a plain text and for a note. A note, an `add` and an `update` of release 0.444.0 get their entries, and the next push answers `known`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_direct_records.py tests/roadmap/test_brain_pending.py`
- [x] 1.3 The plan gives the decisions of the run on the texts of one scope.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_direct_records.py tests/roadmap/test_brain_proposals.py`

## 2. A key of another type stops no purge

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_purge.py`, `tests/roadmap/test_brain_purge.py`.

- [x] 2.1 Add the test: a text and a list under the pending prefix and a set under the prefix of the job digests, beside an entry, a copy and a digest. Then read the types in one round trip.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_purge.py`

## 3. A source has a limit of its length

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_memory.py`, `tests/roadmap/test_brain_pending.py`, `tests/roadmap/test_brain_memory.py`.

- [x] 3.1 Add the tests: a source of 2,049 characters in a request, in a waiting record and in a note, and one of 2,048 characters. Then add the limit.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_pending.py tests/roadmap/test_brain_memory.py`
