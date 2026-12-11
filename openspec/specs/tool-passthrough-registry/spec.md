# tool-passthrough-registry Specification

## Purpose

Defines the pass-through tool registry (`src/devops_cli/core/passthrough.py`), never-wrapped `gh` verb constraints, and the architecture decision record for mirroring underlying CLI tool names, options, and API routes.

## Requirements

### Requirement: ADR records the pass-through rule in MADR 4 form
The project SHALL add the next free ADR (`0037`) in MADR 4 form under `docs/adr/`, recording the 2026-11-12 owner rule on #5223 that tool commands take the command names and options of the tool and pass arguments through, while API-based tool commands take API route names.

#### Scenario: ADR record and README index validate
- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both exit 0 and `docs/adr/README.md` indexes ADR `0037`

### Requirement: Pass-through registry holds the gh run list entry
`devops_cli.core.passthrough.REGISTRY` SHALL map `'gh run list'` to a frozen `PassthroughEntry` with `devops_paths` containing `'devops gh run list'`, `runner` equal to `run_gh`, `mode` equal to `'read'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, a `page_rule` naming `'-L'` and `'--limit'`, and an `mcp_allowlist` whose entries each define `arity` and `cap` and belong to `owned_options`.

#### Scenario: Registry entry exposes complete typed contract
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh run list']`
- **THEN** every required field and invariant holds

### Requirement: Never-wrapped gh verbs are excluded from the registry
`devops_cli.core.passthrough.NEVER_WRAPPED` SHALL equal `{'pr merge', 'auth', 'secret set', 'repo delete', 'release'}`, and no key in `REGISTRY` (with or without a leading `'gh '` prefix) MAY equal or begin with any listed verb plus a space.

#### Scenario: Never-wrapped list stays enforced
- **WHEN** `tests/core/test_passthrough.py` checks `NEVER_WRAPPED` against all `REGISTRY` keys
- **THEN** all five verbs are present in `NEVER_WRAPPED` and zero registry entries match a never-wrapped verb

### Requirement: Registered devops paths resolve in the CLI tree
Every command string in `devops_paths` for every entry in `REGISTRY` SHALL resolve to a registered command via `resolve_devops_argv`.

#### Scenario: All entry devops paths resolve
- **WHEN** `tests/core/test_passthrough.py` resolves each path in every `REGISTRY` entry
- **THEN** `resolve_devops_argv` returns `None` for every path

### Requirement: Pass-through registry holds gh issue write entries
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh issue create'`, `'gh issue edit'`, `'gh issue close'`, `'gh issue reopen'`, and `'gh issue transfer'` with `runner` equal to `run_gh`, `mode` equal to `'write'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, and `mcp_allowlist` whose entries all belong to `owned_options`.

#### Scenario: Registry contains valid write contracts for all four issue writes
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh issue create']`, `REGISTRY['gh issue edit']`, `REGISTRY['gh issue close']`, `REGISTRY['gh issue reopen']`, and `REGISTRY['gh issue transfer']`
- **THEN** every entry has `mode == 'write'`, `runner is run_gh`, valid `mcp_allowlist` keys inside `owned_options`, and resolves cleanly via `resolve_devops_argv`

### Requirement: Wrapper short flags never conflict with wrapped tool options

Wrapper commands SHALL remove conflicting short flags (`-t` on `devops scan trivy --type`, `-f` on `devops scan trivy --format`, `-c` on `devops test run --changed`, `-s` on `devops test load --summary-export`, `-t` on `devops k8s stream-logs --tail`, and `-l` on `devops gh metrics --limit`) while keeping every long option intact.

#### Scenario: Conflicting short flags are absent from wrapper command help

- **WHEN** `tests/core/test_tool_short_flags.py` inspects the Click parameters and `--help` output of `devops scan trivy`, `devops test run`, `devops test load`, `devops k8s stream-logs`, and `devops gh metrics`
- **THEN** none of the removed short flags appear on those options and every long option remains present

### Requirement: Versioned short-flag registry detects wrapper collisions across the CLI tree

`devops_cli.core.tool_short_flags` SHALL record pinned tool versions and tool short-flag mappings for `trivy`, `pytest`, `k6`, `stern`, and `gh`, and SHALL fail collision checks when a mapped wrapper binds a short flag to a different long option than the tool defines or binds a devops-owned option to a short flag defined by the tool, while passing when a short flag maps to the tool's matching long option.

#### Scenario: Collision checker catches mismatches and allows aligned flags

- **WHEN** `tests/core/test_tool_short_flags.py` runs `find_short_flag_collisions` on the live `devops` CLI tree and on synthetic Click commands with mismatched short flags, conflicting devops-owned short flags, and aligned short flags (`-n` to `--namespace`)
- **THEN** the live CLI tree reports zero collisions, mismatched and devops-owned synthetic cases fail, and aligned short flags pass

### Requirement: Pass-through registry holds gh status, gh label list, and gh secret list read entries
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh status'`, `'gh label list'`, and `'gh secret list'` with `runner` equal to `run_gh`, `mode` equal to `'read'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, and `mcp_allowlist` whose entries all define caps and belong to `owned_options`.

#### Scenario: Registry contains valid read contracts for status, label list, and secret list
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh status']`, `REGISTRY['gh label list']`, and `REGISTRY['gh secret list']`
- **THEN** every entry has `mode == 'read'`, `runner is run_gh`, valid `mcp_allowlist` keys inside `owned_options`, and resolves cleanly via `resolve_devops_argv`

### Requirement: Pass-through registry holds gh repo, gh ruleset, gh variable, and gh org entries
`devops_cli.core.passthrough.REGISTRY` SHALL register the approved `gh repo` (excluding `delete`), `gh ruleset`, `gh variable`, and `gh org list` leaf commands with `runner` equal to `run_gh`, positive `run_cost` and `timeout`, valid `mcp_allowlist` keys inside `owned_options`, explicit `'read'` or `'write'` mode, and resolving `devops_paths`.

#### Scenario: Approved repo, ruleset, variable, and org entries exist
- **WHEN** `tests/core/test_passthrough.py` inspects the approved keys (`gh repo` view, list, edit, archive, unarchive, rename, autolink list/view/create/delete, deploy-key list/add/delete; `gh ruleset` list/view/check; `gh variable` list/get/set/delete; `gh org list`)
- **THEN** each key has the required read/write mode, positive cost and timeout, valid `mcp_allowlist`, resolving `devops_paths`, and `'gh repo delete'` stays absent

### Requirement: Pass-through write guard refuses agent callers on write entries
`devops_cli.core.passthrough.require_passthrough_write_access` SHALL refuse an agent caller when the registered entry's `mode` is `'write'` before constructing a request or dry-run plan, while permitting person callers and `'read'` entries.

#### Scenario: Agent write is refused at registry guard
- **WHEN** `require_passthrough_write_access` runs under an agent caller for any approved write verb (`gh repo edit`, `gh repo archive`, `gh repo unarchive`, `gh repo rename`, `gh repo autolink create`, `gh repo autolink delete`, `gh repo deploy-key add`, `gh repo deploy-key delete`, `gh variable set`, `gh variable delete`)
- **THEN** it raises a `DevOpsCLIError` refusal and records zero `gh` calls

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

### Requirement: Group tool map
`devops_cli.core.passthrough.GROUP_TOOLS` SHALL map each external-tool command group without per-verb `REGISTRY` entries (`k8s`, `kustomize`, `tf`, `uv`, `test`, `pipeline`, `docker sign`, and `docker verify`) to the non-empty executable name that the group mirrors, and every mapped group SHALL resolve in the CLI tree via `resolve_devops_argv`.

#### Scenario: Every mapped group resolves and names its tool
- **WHEN** `tests/core/test_passthrough.py` walks each group in `GROUP_TOOLS`
- **THEN** `resolve_devops_argv(group.split())` returns `None` and the mapped tool name is non-empty
