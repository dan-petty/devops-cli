# Design: #7315

## Decisions
- Add pure helper `empty_gate_modules(cases_by_module)` in `src/devops_cli/ci/gate_runner.py` so `tests/ci/test_gate_runner.py` imports a `src/` module that fails at collection against `origin/main` in `fail-to-pass`.
- Update `tests/gate/runner.py` (`main`) to build `cases_by_module`, run all collected cases, log `<row>: <module> failed: no cases collected` to `sys.stderr` for each empty module, and return `1` whenever any module is empty.
- Add `CONST_GATE_SHARED_HARNESS_FILES = frozenset({"runner.py"})` and exclude it in `is_gate_module` (`src/devops_cli/ci/fail_to_pass.py`) so Fail-to-Pass does not refuse changes to `tests/gate/runner.py` as an unowned gate module.
