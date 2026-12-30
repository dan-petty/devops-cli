# Spec Delta

## REMOVED Requirements

### Requirement: Cloudflare commands match API route nouns and verbs
**Reason**: It demanded that six deleted command paths exit 2. Click refuses each unknown command, so that check finds no fault of the product.
**Migration**: The requirement "Cloudflare command names follow the API routes" keeps the behavior.

## ADDED Requirements

### Requirement: Cloudflare command names follow the API routes
The `devops cloudflare` group SHALL expose `dns-records list|sync|delete`, `tunnel configurations get|sync`, `access apps list|sync`, and `access apps policies list <app_id>`, keep `status` as a project verb, and preserve `--zone-id`, `--account-id`, `--tunnel-id`, `--type`, and `--name`.

#### Scenario: The commands match the routes
- **WHEN** `tests/commands/test_api_command_names.py` checks `cloudflare` route names
- **THEN** the command paths match their API routes
