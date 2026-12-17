# Tasks

## 1. Behavior

- [x] 1.1 Write failing test
  - Verification: `$ uv run pytest tests/core/test_process_contract.py -k leftover_process`
- [x] 1.2 Stop the holders of the `TMPDIR` before the removal
  - Verification: `$ uv run pytest tests/core/test_process_contract.py`

## 2. Documents

- [x] 2.1 Update ARCHITECTURE.md
  - Verification: `$ uv run devops docs check`
