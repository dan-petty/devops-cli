# Print the dashboard JSON of grafana dashboards get on stdout

## Why

Closes #8942. `devops grafana dashboards get <uid>` is a read command, and its help says "Get a dashboard JSON by UID.", but with no `--output` it writes `<uid>.json` into the current folder and prints a success line. A triage run left a 77 KB untracked file in the work tree. `-o -` writes a file named `-`, and a path outside the current folder is refused, so the command cannot send the JSON to stdout. The file default stayed from the old `export` command (#7766). The CLI guidelines say that primary output goes to stdout and that `-` means stdout.

## What Changes

- With no `--output`, or with `--output -`, the command prints the dashboard JSON on stdout with `emit_serialized`, writes no file and prints no success line, so `| jq` parses it.
- `--output <path>` keeps the path check, the file write and the `Exported` line.
- `--output` of this command has its own help text that gives the default. `docs/commands/grafana.md` and `docs/MCP_TOOLS.md` are regenerated.
- The capability `monitoring-api-commands` gains the requirement.

## Capabilities

- `monitoring-api-commands`: the get command prints on stdout by default.

## Impact

A caller that relied on the file `<uid>.json` must pass `--output <uid>.json` or redirect stdout.

## Feasibility

On `origin/main` the two new tests fail: the output is a success line, not JSON, and a file is written. After the change they pass, and the existing test of `--output <path>` and `test_api_command_names.py` pass.

## Existing Tool Considered

The helper `emit_serialized` already prints a payload on stdout, as `devops cloudflare tunnel configurations get --json` uses it. Shell redirection writes stdout to any path. No new output code is needed.
