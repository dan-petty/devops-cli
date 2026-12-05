# Tasks

## 1. Behavior

- [x] 1.1 Update `tests/tf/test_converge.py` with tests for resource-type allowlist, ruleset updates on other repos, repository creates, delete/replace/other-type refusals, and patched empty constant refusal.
  - Verification: `$ uv run pytest -n 0 tests/tf/test_converge.py`
- [x] 1.2 Replace `CONST_TF_CONVERGE_ALLOWED_CHANGES` with `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`, update `src/devops_cli/tf/converge.py` and `src/devops_cli/lang/en/errors.py`.
  - Verification: `$ uv run pytest -n 0 tests/tf/test_converge.py`

## 2. Documents

- [x] 2.1 Update and accept ADR 0046, regenerate ADR index via `uv run devops docs generate`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment/headroom if needed.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py && uv run devops docs check`
