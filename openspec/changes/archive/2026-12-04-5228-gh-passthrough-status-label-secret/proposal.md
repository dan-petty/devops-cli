# Proposal: #5228

## Why
`devops gh status` previously fetched the Statuspage summary of githubstatus.com, colliding with `gh status` which reports a user's issues, pull requests, and notifications across subscribed repositories. At the same time, three commands (`devops gh status`, `devops cloudflare service-status`, and `devops status --service`) read the same Statuspage route (`GET /api/v2/summary.json`), and `devops gh label list` and `devops gh secret list` accepted only `--repo` instead of mirroring the read options of `gh`. Following ADR 0037 (#5223), pass-through commands use the tool's command names and read options, while `devops status --service all` serves as the single path to Statuspage summaries.

## What Changes
- Convert `devops gh status`, `devops gh label list`, and `devops gh secret list` into read entries in `devops_cli.core.passthrough.REGISTRY` (`src/devops_cli/core/passthrough.py`) backed by `run_gh`.
- Update `devops gh status` to accept `--json`, `-q/--jq`, `-o/--org`, `-e/--exclude`, `-t/--template`, and `--dry-run`, pass them through to `gh status`, add `"status"` to `CONST_GH_GRAPHQL_GROUPS`, and add an MCP exposure row without any job-role entry.
- Update `devops gh label list` to accept `--repo`/`-R`, `--json`, `-q/--jq`, `-L/--limit`, `-S/--search`, `--sort`, `--order`, `-t/--template`, and `--dry-run` (refusing `-w`/`--web`), while keeping its MCP exposure row and `_EVERY_JOB_ROLE` entry.
- Update `devops gh secret list` to accept `--repo`/`-R`, `--json`, `-q/--jq`, `-e/--env` (parameter `environment`), `-o/--org`, `-a/--app`, `-t/--template`, and `--dry-run`, and add an MCP exposure row without any job-role entry.
- Remove `devops cloudflare service-status` and add a `cloudflare` / `service-status` usage hint in `src/devops_cli/core/usage_hints.yaml` pointing to `devops status --service all`.
- Restrict MCP schemas for `gh_status`, `gh_label_list`, and `gh_secret_list` via `_PATH_PARAM_RESTRICTIONS` in `src/devops_cli/ai/mcp/generator.py` and keep internal `gh label sync`, `gh label audit`, and `gh secret sync` intact.

## Capabilities
- `gh-command-names`: Redefine `status` under `devops gh` to pass through to `gh status`.
- `command-dry-run-class`: Update `cloudflare-request-plans` from ten commands to nine by removing `cloudflare service-status`.
- `tool-passthrough-registry`: Add read pass-through entries for `gh status`, `gh label list`, and `gh secret list`.

## Impact
- `devops status --service all` becomes the single CLI entrypoint for GitHub and Cloudflare Statuspage summaries and `--emit-telemetry`.
- `devops cloudflare service-status` exits `2` with an explicit hint naming `devops status --service all`.
- MCP exposes `gh_status` and `gh_secret_list` (ops catalogue only; no job roles) and bounds `gh_label_list.limit`.
- Generated docs (`docs/commands/gh.md`, `docs/commands/cloudflare.md`, `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`) and MCP snapshots update to match.

## Feasibility
Verified against `src/devops_cli/commands/gh.py`, `src/devops_cli/commands/cloudflare.py`, `src/devops_cli/commands/status_cmd.py`, `src/devops_cli/core/passthrough.py`, `src/devops_cli/core/usage_hints.yaml`, `src/devops_cli/github/rate_limiter.py`, and `gh status --help` / `gh label list --help` / `gh secret list --help`. No workflow, CronJob, or dashboard invokes `devops gh status` or `devops cloudflare service-status`, and `devops status --service all --emit-telemetry` emits the same `devops_cli_upstream_service_status` gauges.

## Existing Tool Considered
The existing `gh` CLI (`status`, `label list`, `secret list`) and `devops status --service all` already provide every capability. No new external tool or custom reader is built.
