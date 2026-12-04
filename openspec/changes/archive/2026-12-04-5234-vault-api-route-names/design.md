# Design

## Decisions
- Use route nouns/verbs after `/v1/sys` and `/v1/auth` base paths: `health`, `read`, `write`, `token revoke-self`, and `leases revoke`.
- Rename `vault audit` to `vault audit-log` because it inspects local in-process lookup records, whereas `sys/audit` in Vault manages audit devices.
- Retain `vault sync` (local keyring copy) and `vault login --method` (configured auth method with `--method` option).
- Convert `leases` into a Typer subgroup with subcommand `revoke <lease_id>`, and add a `token` subgroup with subcommand `revoke-self` so old flag/top-level aliases fail cleanly with exit code 2.
- Keep `CONST_MCP_EXPOSURE_TABLE`, `_PATH_PARAM_RESTRICTIONS`, `NOT_A_FILE_PATH`, and `resource://vault/status` aligned with the renamed commands (`vault read` and `vault health`).
- Extend `tests/commands/test_api_command_names.py` with noun-only `GET /v1/sys/health` support so `GET /v1/sys/health` maps to `devops vault health`.

## Rejected alternatives
- Keep `vault status`, `vault get`, `vault set`, `vault logout`, `vault leases --revoke`, or `vault audit` as hidden aliases: ADR 0037 removes legacy command names rather than carrying duplicate aliases.
- Expose `vault write` or `--show` via MCP: `SECURITY.md` forbids MCP tools from taking secret values or printing them.
