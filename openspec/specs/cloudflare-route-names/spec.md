# cloudflare-route-names Specification

## Purpose

Defines the Cloudflare API v4 route-aligned command paths (`dns-records`, `tunnel configurations`, `access apps`) and short-flag consistency across `devops cloudflare`.

## Requirements

### Requirement: Cloudflare commands match API route nouns and verbs
The `devops cloudflare` group SHALL expose `dns-records list|sync|delete`, `tunnel configurations get|sync`, `access apps list|sync`, and `access apps policies list <app_id>`, keep `status` as a project verb, and preserve `--zone-id`, `--account-id`, `--tunnel-id`, `--type`, and `--name`. Removed paths `dns ...`, `tunnel routes`, `tunnel sync`, `access status`, `access sync`, and `access policies` SHALL exit 2.

#### Scenario: Renamed commands resolve and removed paths exit 2
- **WHEN** `tests/commands/test_api_command_names.py` checks `cloudflare` route names and removed command paths
- **THEN** the renamed paths match their API routes and every removed path exits 2

### Requirement: Short option `-f` means `--format` across cloudflare
`devops cloudflare dns-records delete` MUST declare `--force` with no short form so `-f` maps only to `--format` across `cloudflare`.

#### Scenario: Force has no short flag on dns-records delete
- **WHEN** a test inspects `dns-records delete` Click parameters
- **THEN** `--force` binds no `-f` and `--format` binds `-f`
