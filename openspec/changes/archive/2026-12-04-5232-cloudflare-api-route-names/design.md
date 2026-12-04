# Design

## Decisions
- Use `dns-records` (`zones/{zone_id}/dns_records`), `tunnel configurations get|sync` (`cfd_tunnel/{tunnel_id}/configurations`), `access apps list|sync` (`accounts/{account_id}/access/apps`), and `access apps policies list <app_id>` (`access/apps/{app_id}/policies`), keeping `--zone-id`, `--account-id`, `--tunnel-id`, `--type`, and `--name` aligned with route parameters.
- Keep `status` (`user/tokens/verify` + `zones/{zone_id}`) and `sync` (multi-request reconciliation) as project verbs.
- Remove `-f` from `dns-records delete --force` and bind `-f` to `--format` consistently across all `cloudflare` commands.
- Add `cloudflare` coverage to `tests/commands/test_api_command_names.py`, treating `configurations` as a singleton configuration resource (`get` on `GET`) and restricting sub-action derivation (`raw_segments[-2]` placeholder) to non-`GET` methods so nested collection `GET` endpoints (`dns_records`, `apps/{id}/policies`) resolve as `list`.

## Rejected alternatives
- Keep old group names alongside new ones: preserves ambiguous names and lets callers miss API route alignment.
- Keep `-f` as `--force` on `dns-records delete`: conflicts with `-f` as `--format` elsewhere in `cloudflare`.
