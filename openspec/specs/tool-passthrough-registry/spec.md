# tool-passthrough-registry Specification

## Purpose

Defines the pass-through tool registry (`src/devops_cli/core/passthrough.py`), never-wrapped `gh` verb constraints, and the architecture decision record for mirroring underlying CLI tool names, options, and API routes.

## Requirements

### Requirement: ADR records the pass-through rule in MADR 4 form
The project SHALL add the next free ADR (`0037`) in MADR 4 form under `docs/adr/`, recording the 2026-11-12 owner rule on #5223 that tool commands take the command names and options of the tool and pass arguments through, while API-based tool commands take API route names.

#### Scenario: ADR record and README index validate
- **WHEN** `uv run devops ci test tests/invariants/test_adr_records.py` and `uv run devops docs check` run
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
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh issue create'`, `'gh issue edit'`, `'gh issue close'`, and `'gh issue reopen'` with `runner` equal to `run_gh`, `mode` equal to `'write'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, and `mcp_allowlist` whose entries all belong to `owned_options`.

#### Scenario: Registry contains valid write contracts for all four issue writes
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh issue create']`, `REGISTRY['gh issue edit']`, `REGISTRY['gh issue close']`, and `REGISTRY['gh issue reopen']`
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
