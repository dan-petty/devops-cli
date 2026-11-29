# Tasks

## 1. Behavior

- [x] 1.1 Update `_settings_loads_of` in `tests/ai/spend/test_ai_spend_pricing.py` to inspect `x_load_settings__mutmut_mutants` when wrapped by mutmut
  - Verification: `$ uv run pytest -n 0 tests/ai/spend/test_ai_spend_pricing.py -k "test_a_priced_request_loads_the_settings_at_most_once or test_settings_loads_of_ignores_shared_mutmut_stats_trampoline"`
- [x] 1.2 Add `test_settings_loads_of_ignores_shared_mutmut_stats_trampoline` in `tests/ai/spend/test_ai_spend_pricing.py`
  - Verification: `$ uv run pytest -n 0 tests/ai/spend/test_ai_spend_pricing.py -k test_settings_loads_of_ignores_shared_mutmut_stats_trampoline`
- [x] 1.3 Remove the `--deselect` entry for `test_a_priced_request_loads_the_settings_at_most_once` from `pyproject.toml`
  - Verification: Verified in a prepared mutmut stats tree run

## 2. Verification

- [x] 2.1 Run `tests/ai/spend/test_ai_spend_pricing.py` and mutation/invariant tests
  - Verification: `$ uv run pytest tests/ai/spend/test_ai_spend_pricing.py tests/ci/test_ci_mutate.py tests/invariants/test_living_specs.py`
- [x] 2.2 Run CI static, format, docs, openspec, test-tree, and constructs checks
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
