# Tasks

## 1. The gate and the status

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_gate.py`, `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/commands/brain.py`, `tests/roadmap/test_brain_gate.py`, `tests/commands/test_brain_endpoint_writes.py`, `tests/commands/test_brain_status_and_export.py`, `tests/conftest.py`.

- [x] 1.1 Write the tests of the gate, of a write and of the status, with and without the setting. Keep the file of the workstation out of each test.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_gate.py tests/commands/test_brain_endpoint_writes.py tests/commands/test_brain_status_and_export.py` (the tests fail before task 1.2)
- [x] 1.2 Read the file of the hook when the setting has no value, and name the file in the status.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_gate.py tests/commands/test_brain_endpoint_writes.py tests/commands/test_brain_status_and_export.py`

## 2. The documents

Kind: docs. Changes: `SECURITY.md`, the skill `project-brain` in its 3 roots, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/help.py`, generated references.

- [x] 2.1 Say which file the gate reads, and regenerate the references.
  - Verification: `$ uv run devops docs check`
