# Tasks

## 1. Behavior

- [x] 1.1 Add regression tests for lazy nested-repo lookup (`tests/commands/test_repos.py`), session guard & tempdir teardown (`tests/invariants/test_hermetic_floor.py`), and ASCII parametrize IDs (`tests/output/test_network_table_color.py`), verifying failure before fixes.
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_repos.py tests/invariants/test_hermetic_floor.py tests/output/test_network_table_color.py`
- [x] 1.2 Fix `_is_nested_by_design` (`src/devops_cli/core/repo.py`), `tests/conftest.py`, `tests/output/test_network_table_color.py`, `calls_of` (`tests/support/call_counts.py`), `_settings_loads_of` (`tests/ai/spend/test_ai_spend_pricing.py`), and `[tool.mutmut]` in `pyproject.toml` so `mutmut` completes full stats collection (`mutants/mutmut-stats.json` with `duration_by_test` and `tests_by_mangled_function_name`) and executes clean + mutant tests end-to-end (`make mutate MUTANTS='devops_cli.ai.personas.lens.*'`).
  - Verification: `$ make mutate MUTANTS='devops_cli.ai.personas.lens.*'`

## 2. Documents

- [x] 2.1 Verify `openspec validate --all --strict`, `make lint`, and targeted `make test` checks pass without introducing doc drift.
  - Verification: `$ uv run devops openspec validate 7905-mutate-complete-stats-run --strict && uv run devops docs check`
