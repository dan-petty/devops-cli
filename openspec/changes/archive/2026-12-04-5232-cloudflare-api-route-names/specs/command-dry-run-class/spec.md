# command-dry-run-class Delta Specification

## REMOVED Requirements

### Requirement: cloudflare-dry-run-request-plans
**Reason**: #5232 renames `dns`, `tunnel routes|sync`, and `access status|sync|policies` to `dns-records`, `tunnel configurations`, and `access apps` route names.
**Migration**: The requirement `cloudflare-api-route-request-plans` holds the same `request-plan` dry-run contract under the renamed command paths.

## ADDED Requirements

### Requirement: cloudflare-api-route-request-plans
Nine commands in `cloudflare` SHALL carry the `request-plan` dry-run class:
`cloudflare status`, `cloudflare dns-records list`, `cloudflare dns-records sync`, `cloudflare dns-records delete`, `cloudflare tunnel configurations get`, `cloudflare tunnel configurations sync`, `cloudflare access apps list`, `cloudflare access apps sync`, and `cloudflare access apps policies list`.
Under dry run, each command SHALL make zero external HTTP requests, open zero sockets, and output its planned requests.

#### Scenario: Dry run on renamed cloudflare commands
- **WHEN** user executes any of the nine `cloudflare` commands with `--dry-run`
- **THEN** each command prints its planned HTTP requests and makes zero external calls
