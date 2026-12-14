# Tasks: #9197

## Implementation

- [x] 1.1 Defer `statsmodels` and `scipy` imports in `effect.py`, `version_compare.py`, `outcome_fit.py`, and `precision.py`.
- [x] 1.2 Add `TID253` and `banned-module-level-imports = ["statsmodels", "scipy", "pandas"]` in `pyproject.toml`.

## Verification

- [x] 2.1 Add `tests/roadmap/test_imports.py`, verify `uv run ruff check src`, verify existing statistical tests pass unchanged, and run `openspec-validate`.
