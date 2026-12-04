# Proposal: #5232

## Why
`devops cloudflare` previously used internal nouns and verbs (`dns`, `tunnel routes`, `access status`, `access policies`) that obscured the Cloudflare API v4 endpoints they call. It also bound `-f` to `--format` on `dns list` while binding `-f` to `--force` on `dns delete`. Per ADR 0037 (#5223), HTTP API commands adopt the API route segment names while project verbs (`sync`, `status`) stay when a command spans multiple endpoints.

## What Changes
- Rename `devops cloudflare dns list|sync|delete` to `devops cloudflare dns-records list|sync|delete`.
- Rename `devops cloudflare tunnel routes|sync` to `devops cloudflare tunnel configurations get|sync`.
- Rename `devops cloudflare access status|sync|policies` to `devops cloudflare access apps list|sync` and `devops cloudflare access apps policies list <app_id>`.
- Drop `-f` from `dns-records delete --force` so `-f` means `--format` across the `cloudflare` group.
- Keep `devops cloudflare status` and `sync` commands as project verbs, keep route option names (`--zone-id`, `--account-id`, `--tunnel-id`, `--type`, `--name`), and add `cloudflare` coverage to `tests/commands/test_api_command_names.py`.
- Update tests, generated CLI reference (`docs/CLI_REFERENCE.md`, `docs/commands/cloudflare.md`, `docs/ENV_VARS.md`), live docs (`docs/CLUSTER.md`), settings description, and error hints (`src/devops_cli/exceptions/gitea.py`).

## Capabilities
- `cloudflare-route-names`: Rename `cloudflare` subcommands to match Cloudflare API v4 route nouns and verbs, standardize `-f` to `--format`, and reject removed paths with exit 2.
- `command-dry-run-class`: Update `cloudflare-dry-run-request-plans` to list the nine renamed `cloudflare` request-plan commands.

## Impact
- `devops cloudflare dns ...`, `devops cloudflare tunnel routes|sync`, and `devops cloudflare access status|sync|policies` exit `2` with usage errors.
- Users and automation invoke `dns-records`, `tunnel configurations`, and `access apps` paths matching Cloudflare API routes.
- No `--force` short flag `-f` exists on `dns-records delete`.

## Feasibility
Verified against `src/devops_cli/commands/cloudflare.py`, `src/devops_cli/cloudflare/cloudflare_plans.py`, `tests/commands/test_api_command_names.py`, `docs/CLUSTER.md`, `src/devops_cli/config/settings.py`, and `src/devops_cli/exceptions/gitea.py`. #5228 and #5231 are closed and merged on `origin/main`.

## Existing Tool Considered
The Cloudflare API v4 specification defines all route segments (`dns_records`, `cfd_tunnel/.../configurations`, `access/apps`, `access/apps/.../policies`). No external tool or new library is introduced; this change renames existing `devops cloudflare` commands only.
