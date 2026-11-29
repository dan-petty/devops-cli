# Proposal: #6476

## Why

`tests/ai/spend/test_ai_spend_pricing.py::test_a_priced_request_loads_the_settings_at_most_once` passes in a plain run of the `mutants/` tree, but fails during mutmut stats collection (`MUTANT_UNDER_TEST=stats`). `_settings_loads_of` counted frame calls matching `settings_module.load_settings.__code__`. In a mutmut-transformed module, `load_settings` and every other wrapped function share the same `_trampoline_wrapper.__code__` code object from `mutmut.mutation.trampoline.wrap_in_trampoline`, so `_settings_loads_of` counted 10 wrapped calls instead of 1 `load_settings` execution.

## What Changes

- `tests/ai/spend/test_ai_spend_pricing.py`: update `_settings_loads_of` to read the underlying code objects from `settings_module.x_load_settings__mutmut_mutants` when mutmut replaced `load_settings` with a trampoline, falling back to `{settings_module.load_settings.__code__}` in plain runs.
- `tests/ai/spend/test_ai_spend_pricing.py`: add `test_settings_loads_of_ignores_shared_mutmut_stats_trampoline` to verify `_settings_loads_of` counts only `load_settings` calls when `MUTANT_UNDER_TEST=stats` uses the shared trampoline wrapper.
- `pyproject.toml`: remove the `--deselect=tests/ai/spend/test_ai_spend_pricing.py::test_a_priced_request_loads_the_settings_at_most_once` override from `pytest_add_cli_args_test_selection`.
- Set `skip_specs: true` in `.openspec.yaml` because this change affects test inspection and mutation-testing configuration only, not CLI behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- `test_a_priced_request_loads_the_settings_at_most_once` runs during mutmut stats collection instead of being deselected in `pyproject.toml`.
- Plain pytest runs continue to match `settings_module.load_settings.__code__` directly without changing product code.

## Feasibility

- Verified `mutmut.mutation.trampoline.wrap_in_trampoline` and `mutmut.mutation.trampoline_templates` keep every mutant implementation, plus `_mutmut_orig`, in `x_<name>__mutmut_mutants`.
- Verified `tests/invariants/test_architectural_invariants.py` forbids `# pragma: no mutate` in `src/`, so keeping the trampoline seam in the test satisfies both mutmut stats runs and architectural invariants.

## Existing Tool Considered

Built-in Python `sys.setprofile` inspection against mutmut's existing `x_load_settings__mutmut_mutants` dispatch dictionary.
