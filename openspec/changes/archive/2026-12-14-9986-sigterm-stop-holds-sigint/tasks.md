# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a SIGINT during the stop of a child that ignores SIGTERM, and a real SIGINT during the wait for the export
  - Verification: `$ uv run pytest tests/telemetry/test_sigterm_export.py tests/core/test_process_contract.py -k "sigint"`
- [x] 1.2 Move the SIGINT hold to `src/devops_cli/core/sigint_hold.py` and hold SIGINT in `SigtermExport._stop`
  - Verification: `$ uv run pytest tests/telemetry/test_sigterm_export.py tests/core/test_process_contract.py tests/core/test_process.py tests/roadmap/test_attempt_kill.py`

## 2. Documents

- [x] 2.1 Add the requirement "The stop of SigtermExport holds SIGINT", correct the fault requirement, and update `ARCHITECTURE.md` and the docstrings
  - Verification: `$ uv run openspec validate --all --strict`
