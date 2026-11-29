# Proposal: #7315

## Why
`tests/gate/runner.py` (`main`) currently exits 0 when a gate module supplies zero cases, so a row whose checks are deleted or uncollected passes silently.

## What Changes
- Add `empty_gate_modules` in `src/devops_cli/ci/gate_runner.py` returning the names of modules that yield no case.
- Update `tests/gate/runner.py` (`main`) to report each empty gate module to standard error and exit `1`.
- Treat `tests/gate/runner.py` as shared harness in `src/devops_cli/ci/fail_to_pass.py` (`is_gate_module`) so edits to `runner.py` are not refused as an unowned gate module.
- Update `tests/ci/test_fail_to_pass.py` (`tests/gate/k8s_render.py` as unowned sample, plus shared-runner coverage) and add `tests/ci/test_gate_runner.py`.

## Capabilities
- `ci-fail-to-pass`: treat `tests/gate/runner.py` as shared harness and verify empty gate module rejection.

## Impact
- Added: `src/devops_cli/ci/gate_runner.py`, `tests/ci/test_gate_runner.py`.
- Modified: `tests/gate/runner.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ci/fail_to_pass.py`, `tests/ci/test_fail_to_pass.py`.

## Feasibility
Confirmed against `tests/gate/runner.py`, `src/devops_cli/ci/fail_to_pass.py`, `src/devops_cli/config/constants.py`, and `tests/ci/test_fail_to_pass.py`.

## Existing Tool Considered
None found (#7315 alternatives verdict `none`). `tests/gate/runner.py` is the project's custom check harness; estimated cost to add the helper and harness allowlist is ~20k tokens and ~1 hour.
