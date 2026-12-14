## Context

`pyproject.toml` bans module-level imports of `statsmodels`, `scipy`, and `pandas` (`TID253`) so collection and CLI startup avoid loading heavy scientific packages.

## Decisions

- **Function-level import in `test_paired_comparison_b2_vs_b0_and_scipy_settings`**: `scipy.stats` is used only in this single test function; importing it locally satisfies `TID253` without changing test behavior.
