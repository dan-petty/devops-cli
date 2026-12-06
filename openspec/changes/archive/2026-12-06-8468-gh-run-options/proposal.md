# Proposal: #8468

## Why

`devops gh run list` declared `-n` and `-f/--format` while refusing the real `gh` options owned by `REGISTRY["gh run list"]` (`-L/--limit`, `-w/--workflow`, `-s/--status`, `--json`, `-q/--jq`). `devops gh run view` lacked `--json`, `-q/--jq`, `-a/--attempt`, `--exit-status`, and any `REGISTRY` entry, and `devops gh run download` did not exist. ADR 0037 requires pass-through commands to match the underlying tool's names and options and register every owned option in `REGISTRY`.

## What Changes

- Replace `runs_list_cmd` fixed formatting and `-n`/`-f/--format` options in `src/devops_cli/commands/gh.py` with pass-through Click declarations matching `REGISTRY["gh run list"]` (`-L/--limit`, `-b/--branch`, `-w/--workflow`, `-s/--status`, `--json`, `-q/--jq`, `-R/--repo`), sending only caller-supplied options via `runs_list_args` and printing `gh` output and exit code verbatim.
- Extend `runs_view_cmd`, `run_view_args`, `runs_view_requests`, and `fetch_workflow_run_view` with `--json`, `-q/--jq`, `-a/--attempt`, and `--exit-status`, using `DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS`.
- Add `devops gh run download` (`runs_download_cmd`, `run_download_args`, `runs_download_requests`) supporting `-n/--name`, `-p/--pattern`, `-D/--dir`, and `-R/--repo` with `--dry-run`, excluded from MCP exposure because it writes local files.
- Register `"gh run view"` and `"gh run download"` in `src/devops_cli/core/passthrough.py` and add bounded parameter rules for `("gh", "run", "list")` and `("gh", "run", "view")` in `src/devops_cli/ai/mcp/generator.py` plus MCP tool listing snapshot update.
- Add `-n` and `--format` usage hints for `gh run list` in `src/devops_cli/core/usage_hints.yaml`, update `tests/commands/test_cli_format_adoption.py` and caller tests, and regenerate `docs/commands/gh.md` and `docs/MCP_TOOLS.md`.
- Add `test_every_entry_owned_options_are_declared_by_devops_command` in `tests/core/test_passthrough.py` comparing every `REGISTRY` entry's owned flags against its Click command parameters.

## Capabilities

- `gh-command-names`
- `tool-passthrough-registry`

## Impact

- Agents and operators invoke `devops gh run list`, `view`, and `download` using real `gh` options (`-L`, `-w`, `-s`, `--json`, `-q`, `-a`, `--exit-status`, `-n`, `-p`, `-D`).
- `gh_run_list` and `gh_run_view` MCP tools expose `--json` (`json_fields`) and `--jq` (`jq_expr`) within registry allowlist caps; `gh_run_download` remains excluded from MCP.

## Feasibility

- Verified directly against `src/devops_cli/core/passthrough.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/github/run_view.py`, `src/devops_cli/ai/mcp/generator.py`, and fail-first runs of `test_every_entry_owned_options_are_declared_by_devops_command` and CLI pass-through tests.

## Existing Tool Considered

Wraps GitHub CLI (`https://github.com/cli/cli`, MIT) via the repository's Click option declarations, `_run_gh_passthrough`, and `REGISTRY` contract (ADR 0037); builds no custom flag parser.
