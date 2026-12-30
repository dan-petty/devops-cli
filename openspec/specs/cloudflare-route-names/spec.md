# cloudflare-route-names Specification

## Purpose

Defines the Cloudflare API v4 route-aligned command paths (`dns-records`, `tunnel configurations`, `access apps`) and short-flag consistency across `devops cloudflare`.

## Requirements

### Requirement: Short option `-f` means `--format` across cloudflare
`devops cloudflare dns-records delete` MUST declare `--force` with no short form so `-f` maps only to `--format` across `cloudflare`.

#### Scenario: Force has no short flag on dns-records delete
- **WHEN** a test inspects `dns-records delete` Click parameters
- **THEN** `--force` binds no `-f` and `--format` binds `-f`

### Requirement: Cloudflare command names follow the API routes
The `devops cloudflare` group SHALL expose `dns-records list|sync|delete`, `tunnel configurations get|sync`, `access apps list|sync`, and `access apps policies list <app_id>`, keep `status` as a project verb, and preserve `--zone-id`, `--account-id`, `--tunnel-id`, `--type`, and `--name`.

#### Scenario: The commands match the routes
- **WHEN** `tests/commands/test_api_command_names.py` checks `cloudflare` route names
- **THEN** the command paths match their API routes
