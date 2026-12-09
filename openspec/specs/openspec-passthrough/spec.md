# openspec-passthrough Specification

## Purpose

Expose upstream `@fission-ai/openspec` `2.3.0` read verbs, `update`, and `archive` flags under `devops openspec` while preserving isolated configuration, telemetry opt-outs, version pinning, and post-archive validation.

## Requirements

### Requirement: Validate and read verbs pass through via OpenSpecTool.run
`devops openspec validate`, `list`, `show`, `status`, and `instructions` SHALL be registered as `read` entries in `src/devops_cli/core/passthrough.py` with `runner=OpenSpecTool.run` and SHALL pass arguments through under `isolated_openspec` with telemetry opt-outs, no socket connections, verbatim stdout/stderr forwarding, and preserved exit codes.

#### Scenario: Validate, list, show, status, and instructions pass through
- **WHEN** a test invokes `devops openspec validate --all --strict`, `devops openspec validate my-change`, `devops openspec list --json`, `devops openspec show my-change`, `devops openspec status --change my-change`, or `devops openspec instructions apply --change my-change`
- **THEN** the tool stub receives matching argvs with isolated `XDG_CONFIG_HOME` and telemetry opt-outs, makes zero network connections, prints output unchanged, and returns the stub exit code

### Requirement: Update replaces regenerate and preserves version guard
`devops openspec update` SHALL verify the pinned binary version first, then invoke `openspec update --force` with forwarded flags, while `devops openspec regenerate` *(example)* SHALL exit 2 with a usage hint naming `devops openspec update` and `openspec check` SHALL hint `devops openspec validate --all --strict`.

#### Scenario: Update runs version guard and regenerate hints update
- **WHEN** a test runs `devops openspec update --json` or `devops openspec regenerate` *(example)*
- **THEN** `update --json` runs `--version` followed by `update --force --json` and preserves its exit code, while `regenerate` exits 2 pointing to `devops openspec update`

### Requirement: Archive passes flags and refuses no-validate
`devops openspec archive` SHALL forward `--skip-specs` and `--json` while keeping `--yes`, show both planned commands on `--dry-run`, and refuse `--no-validate` with exit 2 naming post-archive validation.

#### Scenario: Archive flags, dry run, and no-validate refusal
- **WHEN** a test runs `devops openspec archive my-change --skip-specs --json`, `--dry-run`, or `--no-validate`
- **THEN** `--no-validate` exits 2 naming post-archive validation without invoking OpenSpec, `--dry-run` prints both planned commands, and `--skip-specs --json` passes both flags alongside `--yes`

### Requirement: MCP exposes read-only OpenSpec rows
The MCP server SHALL expose `openspec_validate` and `openspec_list` with `readOnlyHint` set to true and `devops openspec new <issue>` SHALL keep its project scaffold contract.

#### Scenario: MCP tool listing includes read-only OpenSpec tools
- **WHEN** a test inspects registered MCP tools
- **THEN** `openspec_validate` and `openspec_list` are present with `read_only_hint is True`
