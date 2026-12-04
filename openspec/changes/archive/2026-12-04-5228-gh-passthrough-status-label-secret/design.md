# Design

## Decisions
- Register `gh status`, `gh label list`, and `gh secret list` as `mode="read"` entries in `REGISTRY` with non-empty `refused_options` (`--hostname`, `--web`, `--user`), bounded `mcp_allowlist` rules inside `owned_options`, and `PageRule` limits.
- Add `"status"` to `CONST_GH_GRAPHQL_GROUPS` (`src/devops_cli/config/constants.py`) so `_detect_porcelain_resource(("status",))` returns `"graphql"`, and leave `gh label list` and `gh secret list` on REST (`"core"`).
- Name the `--env` Python parameter on `list_secrets_cmd` `environment` (matching `sync_secrets_cmd`) so the MCP schema exposes `environment` rather than the free-text sink name `env` and needs no `CONST_MCP_FREE_TEXT_SINK_ALLOWLIST` entry.
- Keep `_get_repo_labels`, `labels_list_args`, `list_secrets_args`, `list_secrets_requests`, and `list_repository_secrets` intact for internal callers (`gh label sync`, `gh label audit`, `gh secret sync`) and introduce dedicated pass-through arg and request-plan builders (`gh_status_args`, `plan_gh_status`, `label_list_args`, `plan_label_list`, `secret_list_args`, `plan_secret_list`) sharing a single output-flag builder (`gh_output_flags`).
- Add a `cloudflare` / `service-status` hint row in `src/devops_cli/core/usage_hints.yaml` with `hint: "Did you mean: devops status --service all"` so the removed subcommand exits `2` cleanly with actionable guidance.
- Remove `"cloudflare service-status"` and `"gh status"` from `CONST_CLI_VALUE_COMMANDS` in `tests/commands/test_cli_format_adoption.py`, because removed commands and `gh` pass-through commands use `gh`'s own `--json`/`--jq`/`--template` flags rather than `--format`.

## Rejected alternatives
- Keep `devops cloudflare service-status` as an alias or leave `devops gh status` reading githubstatus.com: preserves duplicate names and collides with `gh status`.
- Add `gh status` or `gh secret list` to `_EVERY_JOB_ROLE` in `src/devops_cli/roadmap/tools.py`: job tokens are GitHub App installation tokens with no user viewer notifications or Secrets read permission.
- Name the `gh secret list` `--env` parameter `env` and allowlist it: exposes an ambiguous sink name in MCP schemas when `environment` already satisfies the convention of `secret sync`.
