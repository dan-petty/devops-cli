# Design

## Decisions

- **Declare real `gh` flags in Click and pass through unchanged**: `runs_list_cmd`, `runs_view_cmd`, and `runs_download_cmd` bind each `gh` option in Click and forward only caller-specified flags to `gh` through `runs_list_args`, `run_view_args`, `run_download_args`, and `_run_gh_passthrough`, preserving masked `stdout`/`stderr` and exit status.
- **Keep `fetch_workflow_run_view` backwards compatible**: Existing internal callers (such as `implement_pull.py` and `test_a_run_log_is_masked_before_the_run_view_helper_returns_it`) continue calling `fetch_workflow_run_view` with existing kwargs while CLI `runs_view_cmd` routes through `_run_gh_passthrough(..., timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS)`.
- **Register `"gh run view"` and `"gh run download"` in `REGISTRY` and enforce allowlist caps via `_PATH_PARAM_RESTRICTIONS`**: `gh run view` uses `DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS` and refuses `--web`/`--hostname`; `gh run download` sets `mcp_allowlist={}` and stays absent from `CONST_MCP_EXPOSURE_TABLE` so it exposes no MCP tool.
- **Guard option parity across all `REGISTRY` entries**: `test_every_entry_owned_options_are_declared_by_devops_command` resolves every `REGISTRY` entry via `resolve_click_command` and asserts all owned flags exist on the Click command.

## Rejected alternatives

- **Keep fixed `--json` and Rich table formatting on `devops gh run list`**: Violates ADR 0037, breaks caller `--json`/`--jq` expectations, and hides arbitrary `gh` fields.
- **Parse arbitrary passthrough options manually inside Click callbacks**: Duplicates Click validation, breaks shell help/MCP schema introspection, and causes drift from `REGISTRY`.
