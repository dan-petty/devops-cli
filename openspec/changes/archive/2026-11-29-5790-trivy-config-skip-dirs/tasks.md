# Tasks: Skip third-party packages and test fixtures in trivy config

- [x] Update/add failing tests in `tests/config/test_command_builders.py`, `tests/security/test_trivy_config_ignore.py`, and `tests/security/test_builtin_tools.py`.
- [x] Update `CONST_TRIVY_CONFIG_SKIP_DIRS` in `src/devops_cli/config/constants.py` and apply it for `config` scans in `build_trivy_scan_cmd` (`src/devops_cli/config/commands.py`), removing the duplicate loop in `src/devops_cli/security/trivy.py`.
- [x] Remove the `tests/fixtures` entry from `.trivyignore.yaml`.
- [x] Update `openspec/specs/trivy-config-alerts/spec.md` and run `devops ci --check` and `devops ci fail-to-pass --base origin/main`.
