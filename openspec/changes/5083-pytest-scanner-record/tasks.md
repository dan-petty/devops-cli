# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/security/test_scanner_recording_route.py` and add `@pytest.mark.record` tests in `tests/security/test_scanner_record.py`
  - Verification: `$ uv run pytest tests/security/test_scanner_recording_route.py`
- [x] 1.2 Add `record` marker, implement `tests/support/scanner_recording.py`, sanitize `recorded_runs.json`, commit `tests/fixtures/scanner_runs/trees/`, and update recorder docstrings
  - Verification: `$ uv run pytest tests/security/test_scanner_recording_route.py tests/security/test_scanner_contract.py`

## 2. Documents

- [x] 2.1 Update `docs/TESTING.md` and run static CI gates
  - Verification: `$ uv run devops ci --check --only docs,lint,format,typecheck`
