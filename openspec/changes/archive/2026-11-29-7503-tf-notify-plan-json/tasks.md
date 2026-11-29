# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for absent `notify-plan`/`_PLAN_ACTION_COUNT`/`tf_notify_plan`, absent HCL parser symbols in `src/devops_cli/tf/analysis.py`, `tofu graph` DOT parsing, `tofu show -json` `configuration` blast-radius loading without opening HCL files, and `resource_drift`-based `detect_drift` without `missing_from_state`/`orphaned_in_state`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/tf/test_tf_analysis.py tests/commands/test_tf.py tests/commands/test_tf_dry_run.py -q`
- [x] 1.2 Remove `tf notify-plan`, `_PLAN_ACTION_COUNT`, `tf_notify_plan` MCP wiring/confinement/snapshot, HCL parsing (`parse_hcl_directory`, `IaCConfiguration`, `extract_references`, `hcl2.load`), and declared-vs-state comparison (`missing_from_state`, `orphaned_in_state`); implement `parse_dot_graph`, `read_dot_graph`, `parse_plan_graph`, `read_plan_graph`, `blast_radius_from_plan`, and updated `detect_drift`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/tf/test_tf_analysis.py tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/commands/test_format_choices.py tests/commands/test_cli_format_adoption.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_tool_listing.py -q`

## 2. Documents

- [x] 2.1 Regenerate CLI and MCP docs and verify all OpenSpec and CI quality checks
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml devops ci --only lint,format,typecheck,security,docs,test-tree`
