# Tasks: #5227

- [x] Register `openspec validate`, `list`, `show`, `status`, and `instructions` in `src/devops_cli/core/passthrough.py` (`OpenSpecTool.run`, `mode="read"`).
- [x] Add read pass-through commands, rename `regenerate` to `update` with version guard, and update `archive` flags (`--skip-specs`, `--json`, `--no-validate` refusal) in `src/devops_cli/commands/openspec.py` and `src/devops_cli/openspec/archive.py`.
- [x] Expose read-only `openspec list` and `openspec validate` MCP rows and update `src/devops_cli/core/usage_hints.yaml` and help/message strings.
- [x] Update and expand tests in `tests/core/test_openspec_command.py`, `tests/core/test_usage_hints.py`, `tests/commands/test_config_workspace_docs_dry_run.py`, and MCP snapshots; regenerate docs.
