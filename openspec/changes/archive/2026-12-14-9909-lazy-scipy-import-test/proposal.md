## Why

PR #9884 added `scipy` to `banned-module-level-imports` (`TID253`) in `pyproject.toml`, and PR #9902 merged independently with a top-level `import scipy.stats` in `tests/ai/benchmark/test_retrieval_eval.py`, causing repo-wide `ruff check` to fail on `main`.

## What Changes

- Move `import scipy.stats` inside `test_paired_comparison_b2_vs_b0_and_scipy_settings` in `tests/ai/benchmark/test_retrieval_eval.py`.

## Capabilities

### Modified Capabilities
- `retrieval-eval-set`: Keep `tests/ai/benchmark/test_retrieval_eval.py` free of module-level `scipy` imports (`TID253`).

## Impact

- `tests/ai/benchmark/test_retrieval_eval.py`
