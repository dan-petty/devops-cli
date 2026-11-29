# Design

## Decisions
1. **Return selection outcome alongside targets**: Extract `_resolve_test_selection(paths, fallback) -> tuple[list[str] | None, str | None]` (keeping `_resolve_test_targets(paths, fallback)` if any caller needs just targets) returning `(targets, testmon_option)` where:
   - Trigger file or fallback full run -> `(None, "--testmon-noselect")`.
   - Direct test modules/directories only (all selectors `"direct"`) -> `(targets, None)`.
   - Non-empty mapped targets with at least one non-`"direct"` source/helper selector -> `(targets, "--testmon")`.
   - No testable files (`README.md`) -> `([], None)`.
2. **Keep `--repeat` and `--collect-only` free of testmon flags**: Pass `testmon_option` only on non-repeat main pytest runs; `--collect-only` and `_run_shuffled_repeats` do not pass `--testmon` or `--testmon-noselect` so repeat verification and test counting remain unaffected.
3. **Ignore `.testmondata` and lock `pytest-testmon==2.4.1`**: Add `.testmondata` (plus `.testmondata-*`) to `.gitignore` and keep `pytest-testmon==2.4.1` in `dev` dependency group only (no `addopts` change, so full CI gate runs keep existing behavior).

## Rejected alternatives
- **Adding `--testmon` to `pyproject.toml` `addopts`**: Would enable testmon on full CI gate runs and fail `test_the_full_gate_collects_every_test_module`.
- **Removing `SuiteImports` and `coverage_index` now**: Pre-start path callers (`plan_tests`, `devops test run --changed`) and uncached pods require them until #7577 and #7578 land.
