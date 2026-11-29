# Design

## Decisions

- Read `{fn.__code__ for fn in mutants.values()}` from `settings_module.x_load_settings__mutmut_mutants` inside `_settings_loads_of` when present, and fall back to `{settings_module.load_settings.__code__}` in unmutated runs. Because mutmut dispatches every mutated function from `_trampoline_wrapper` directly into `mutants_dict["_mutmut_orig"]` (or the active mutant function) before setting `MutmutCallStack` and invoking it, matching the code objects inside `x_load_settings__mutmut_mutants` counts actual `load_settings` invocations across both plain and `MUTANT_UNDER_TEST=stats` runs while leaving `src/` untouched.

## Rejected alternatives

- Add `# pragma: no mutate` on `load_settings` in `src/devops_cli/config/settings.py`: Rejected because `tests/invariants/test_architectural_invariants.py` forbids `# pragma: no mutate` comments in `src/`.
- Patch or count inside `load_settings` via monkeypatch: Rejected because `#1420` requires `_settings_loads_of` to observe `load_settings` calls through a profile hook without monkeypatching `devops_cli` names.
