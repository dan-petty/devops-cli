# Tasks: Propose pass-through entries for unregistered groups (#7622)

- [x] Add `GROUP_TOOLS` to `src/devops_cli/core/passthrough.py` and export it in `__all__`.
- [x] Read `GROUP_TOOLS` at call time in `src/devops_cli/telemetry/usage_error_report.py`, classify mapped `unknown_command` groups as `passthrough_candidate`, and populate `suggestion` with the mapped tool name.
- [x] Add unit tests in `tests/core/test_passthrough.py` verifying every `GROUP_TOOLS` key resolves in the CLI tree and names a non-empty tool.
- [x] Add unit tests in `tests/telemetry/test_usage_error_report.py` covering all eight mapped groups at 5/3 and 4/3 thresholds, runtime mutation of `GROUP_TOOLS["k8s"]`, unmapped group `tui`, and `unknown_option` under a mapped group.
- [x] Update living specs `tool-passthrough-registry` and `usage-error-ranking` and validate all checks.
