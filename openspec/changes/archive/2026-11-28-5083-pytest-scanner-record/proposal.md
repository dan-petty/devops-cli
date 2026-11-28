# Proposal: #5083

## Why
`tests/fixtures/scanner_runs/` and `tests/fixtures/review_canary/` have no `record`-marked pytest route, while `docker_engine_recording.py`, `valkey_recording.py`, and `git_recording.py` still document `uv run python -c` outside pytest's HOME isolation, and `recorded_runs.json` still contains a literal `/tmp/scanner-recording/tree/app.py` path.

## What Changes
- Register the `record` marker in `pyproject.toml` and deselect it by default in `tests/conftest.py`.
- Add `tests/support/scanner_recording.py` to record clean runs, runs with findings from committed `tests/fixtures/scanner_runs/trees/<tool>/` inputs, and canary outputs in-process with `{tree}` and `{workdir}` path substitution across `argv`, `cwd`, `stdout`, and `stderr`.
- Add `tests/security/test_scanner_record.py` with `@pytest.mark.record` and `@pytest.mark.live(...)` tests for scanner, Docker engine, Valkey, and git recordings, plus `tests/security/test_scanner_recording_route.py` testing the route, sanitization, committed trees, and docstrings.
- Update recorder docstrings (and `docs/TESTING.md`) to name `uv run pytest -m record` instead of `uv run python -c`, replace `/tmp/scanner-recording/tree/app.py` with `{tree}/app.py` in `recorded_runs.json`, and commit the finding input trees under `tests/fixtures/scanner_runs/trees/`.

## Capabilities
- `scanner-recording`: In-process `pytest -m record` fixture recording with sanitized paths and committed finding input trees.

## Impact
- Operators refresh fixture recordings safely inside pytest isolation with `uv run pytest -m record`.

## Feasibility
- Confirmed against `tests/conftest.py`, `pyproject.toml`, `tests/support/fakes/scanners.py`, `tests/support/docker_engine_recording.py`, `tests/support/valkey_recording.py`, `tests/support/git_recording.py`, and `tests/fixtures/scanner_runs/`.

## Existing Tool Considered
- Alternatives check recorded `not-applicable` for this test task; uses existing `pytest` markers and `_deselect_by_marker` hook in `tests/conftest.py`.
