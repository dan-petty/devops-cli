# Tasks

## 1. Skip self-repository `$/` workflow references

Kind: behavior. Changes: `tests/research/test_inventory.py`, `src/devops_cli/research/workflow_pins.py`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Add `test_self_repository_workflow_uses_is_not_a_pin` in `tests/research/test_inventory.py` and confirm it fails before the fix.
  - Verification: `$ uv run pytest tests/research/test_inventory.py -k test_self_repository_workflow_uses_is_not_a_pin`
- [x] 1.2 Update `src/devops_cli/research/workflow_pins.py` and `tests/invariants/test_workflow_contracts.py` to treat `$/` as a local self-repository prefix alongside `./`.
  - Verification: `$ uv run pytest tests/research/test_inventory.py tests/research/test_inventory_repository.py tests/invariants/test_workflow_contracts.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
