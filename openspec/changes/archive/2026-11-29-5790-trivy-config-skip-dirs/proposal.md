# Proposal: Skip third-party packages and test fixtures in trivy config

## Issue

Closes #5790.

## Why

`CONST_TRIVY_CONFIG_SKIP_DIRS` skips `.venv` and `**/.venv` only in `TrivyConfigScanner.build_command`. `build_trivy_scan_cmd` and `plan_trivy_scan` miss `--skip-dirs`, `**/node_modules` and `tests/fixtures` are not skipped, and `.trivyignore.yaml` still carries an expired entry for `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`.

## What Changes

- Add `**/node_modules` and `tests/fixtures` to `CONST_TRIVY_CONFIG_SKIP_DIRS` in `src/devops_cli/config/constants.py`.
- Emit `--skip-dirs` for `CONST_TRIVY_CONFIG_SKIP_DIRS` inside `build_trivy_scan_cmd` (`src/devops_cli/config/commands.py`) when `scan_type == CONST_TRIVY_CONFIG_SCAN_TYPE`, and remove the duplicate loop from `TrivyConfigScanner.build_command` (`src/devops_cli/security/trivy.py`).
- Remove the `tests/fixtures` misconfiguration entry from `.trivyignore.yaml`.
- Update tests in `tests/config/test_command_builders.py`, `tests/security/test_trivy_config_ignore.py`, and `tests/security/test_builtin_tools.py`.

## Capabilities

### Modified Capabilities

- `trivy-config-alerts`: Skip `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures` in shared `trivy config` command builders and drop fixture ignore entries.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/config/commands.py`
- `src/devops_cli/security/trivy.py`
- `.trivyignore.yaml`
- `tests/config/test_command_builders.py`
- `tests/security/test_trivy_config_ignore.py`
- `tests/security/test_builtin_tools.py`
- `openspec/specs/trivy-config-alerts/spec.md`
