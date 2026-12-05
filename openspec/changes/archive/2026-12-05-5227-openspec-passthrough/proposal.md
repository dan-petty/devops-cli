# Proposal: #5227

## Why

Agents frequently type upstream `@fission-ai/openspec` verbs such as `openspec validate`, `openspec list`, `openspec show`, `openspec status`, `openspec instructions`, and `openspec update` under `devops openspec`. Because devops previously exposed only `regenerate`, `archive`, and `new`, those calls exited 2. Meanwhile, `devops openspec archive` lacked `--skip-specs` and `--json` pass-through flags, and `--no-validate` needed explicit refusal because devops validates after every archive.

## What Changes

- Register `openspec validate`, `openspec list`, `openspec show`, `openspec status`, and `openspec instructions` as read entries in `src/devops_cli/core/passthrough.py` backed by `OpenSpecTool.run`, and add matching CLI commands under `devops openspec`.
- Rename `devops openspec regenerate` to `devops openspec update`, keeping the isolated custom profile setup and version guard while forwarding `update --force` plus extra upstream options.
- Update `devops openspec archive` to pass `--skip-specs` and `--json` while keeping `--yes`, printing planned argvs on `--dry-run`, and refusing `--no-validate` with exit 2.
- Expose `openspec validate` and `openspec list` as read-only MCP tools in `CONST_MCP_EXPOSURE_TABLE` with parameter restrictions omitting `--store`.
- Update `src/devops_cli/core/usage_hints.yaml` to replace `validate`/`list` hints with `openspec regenerate -> devops openspec update` and `openspec check -> devops openspec validate --all --strict`.

## Capabilities

- `openspec-passthrough`: Read-only pass-through commands (`validate`, `list`, `show`, `status`, `instructions`), `update`, `archive` flags, MCP exposure, and usage hints.
- `command-dry-run-class`: Updates the dry-run requirement from `openspec regenerate` to `openspec update` and the read pass-through commands.

## Impact

- `src/devops_cli/commands/openspec.py`, `src/devops_cli/core/passthrough.py`, `src/devops_cli/openspec/archive.py`
- `src/devops_cli/core/usage_hints.yaml`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/mcp/generator.py`
- `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, generated command docs, and tests.

## Feasibility

Verified `@fission-ai/openspec` `2.3.0` from `node_modules/.bin/openspec` (`package.json` / `package-lock.json`) by running `--help` for `validate`, `list`, `show`, `status`, `instructions`, `update`, and `archive` in this checkout.

## Existing Tool Considered

Fission-AI/OpenSpec (`2.3.0`, MIT): already installed via `package-lock.json` and executed through `OpenSpecTool.run` with isolated `XDG_CONFIG_HOME` and telemetry opt-outs. No custom spec validator or parser is built.
