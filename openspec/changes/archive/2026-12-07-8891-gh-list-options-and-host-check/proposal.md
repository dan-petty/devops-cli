# Proposal: #8891

## Why
Two gaps remain on `main` against ADR 0037 (`docs/adr/0037-tool-commands-mirror-and-pass-through-options.md`). First, `devops gh pr list`, `devops gh pr diff`, `devops gh pr checks`, `devops pr create`, and `devops gh issue list` omit common `gh` options or use `-n` instead of `-L/--limit`. Second, no `-R/--repo` option across `devops gh` and `devops pr` validates `OWNER/REPO`, and `devops gh api` accepts `--hostname` and URLs for other hosts.

## What Changes
- Register `gh pr list`, `gh pr diff`, `gh pr checks`, and `gh issue list` in `src/devops_cli/core/passthrough.py` refusing `-w/--web` and `--hostname`, plus command-specific unsafe or unsupported flags.
- Update `pr list` (`-L/--limit` replacing `-n`, plus `-A/--author`, `-a/--assignee`, `-l/--label`, `-d/--draft`, `--app`, `-t/--template`), `pr diff` (`--name-only`, `--patch`, `-e/--exclude`), `pr checks` (`--json`, `-q/--jq`, `-t/--template`, `--required`), `pr create` (`-d/--draft`), and `gh issue list` (`-A/--author`, `-a/--assignee`, `--mention`, `--app`, `--type`, repeatable `-l/--label`).
- Add usage hints for `-n`, `--format`, `--watch`/`--fail-fast`/`-i`/`--interval` (`devops pr monitor <number>`), and `--allow-escape-sequences`.
- Publish the updated options and integer caps in `src/devops_cli/ai/mcp/generator.py` and validate `repo` before MCP dispatch.
- Add a shared `OWNER/REPO` check on every `-R/--repo` option across `devops gh` and `devops pr`, and make `devops gh api` refuse `--hostname` and URLs whose host is not `api.github.com` before dispatching or planning.

## Capabilities
- `pr-passthrough`: Extend `pr list`, `pr diff`, `pr checks`, and `pr create` pass-through options and refusals.
- `gh-command-names`: Extend `gh issue list` pass-through options, add usage hints, and enforce `OWNER/REPO` on all `gh` and `pr` `-R/--repo` flags.
- `gh-api-agent-guard`: Refuse `--hostname` and non-`api.github.com` endpoint URLs in `devops gh api`.

## Impact
- CLI users and agents using `devops pr` / `devops gh` get `gh`-aligned options, actionable hints when typing removed flags, and host restriction to `github.com`.
- MCP schemas and generated command/MCP docs update to match the declared options and bounds.

## Feasibility
Confirmed against `origin/main`:
- `uv run devops gh run list -R evil.example.com/o/r --dry-run` plans the request and exits 0.
- `uv run devops gh api --hostname example.com user --dry-run` plans `gh api --hostname` and exits 0.
- `git grep -n` found zero callers of `devops gh pr list -n`.

## Existing Tool Considered
Click/Typer option parsing, `gh` CLI subprocess execution, and Python standard-library `urllib.parse.urlsplit` cover all needs; no third-party library is added.
