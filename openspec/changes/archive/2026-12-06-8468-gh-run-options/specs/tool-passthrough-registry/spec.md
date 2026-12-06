## ADDED Requirements

### Requirement: Registry registers gh run view and gh run download
`REGISTRY` SHALL register `'gh run view'` (with `--json`, `-q/--jq`, `-a/--attempt`, `--exit-status`, refused `--web`/`--hostname`, positive `run_cost`, `DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS`, and MCP exposure of `--json` and `--jq` within allowlist caps) and `'gh run download'` (with `-n/--name`, `-p/--pattern`, `-D/--dir`, and no MCP tool).

#### Scenario: Contracts and MCP exposure for run view and download
- **WHEN** tests inspect `REGISTRY['gh run view']`, `REGISTRY['gh run download']`, and FastMCP tools
- **THEN** both contracts match, `gh_run_list` and `gh_run_view` publish `json_fields` and `jq_expr` within caps, and `gh_run_download` is absent

### Requirement: Every registry owned option is declared on its command
Tests SHALL verify for every entry in `REGISTRY` that every flag in `owned_options` is declared by the resolved Click command.

#### Scenario: Missing Click flag fails registry audit
- **WHEN** a `REGISTRY` entry lists an owned flag missing from its Click command
- **THEN** `test_every_entry_owned_options_are_declared_by_devops_command` fails naming that entry and flag
