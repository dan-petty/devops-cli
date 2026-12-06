# Tasks

## 1. Behavior

- [x] 1.1 Write failing test `test_error_catalog_lists_every_exit_status_constant` in `tests/docs/test_docs.py`
  - Verification: `$ uv run pytest -n 0 -q tests/docs/test_docs.py -k test_error_catalog_lists_every_exit_status_constant`
- [x] 1.2 Build Standard Process Exit Codes rows from `_EXIT_STATUS_MEANINGS` and `CONST_EXIT_*` in `src/devops_cli/docs/generator.py`
  - Verification: `$ uv run pytest -n 0 -q tests/docs/test_docs.py tests/docs/test_exceptions.py`

## 2. Documents

- [x] 2.1 Regenerate `docs/ERRORS.md` and update `openspec/specs/docs-error-catalog/spec.md`
  - Verification: `$ uv run devops docs check`
