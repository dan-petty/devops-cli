# Spec Delta

## MODIFIED Requirements

### Requirement: Only the accept task writes durable entries, through one writer function
The function `write_entries` of `devops_cli.roadmap.brain_store` SHALL be called only by `accept_proposals` of `devops_cli.roadmap.brain_proposals`, and so SHALL `record_deny`.

#### Scenario: Writer callers
- **WHEN** a test scans the source tree of `src/devops_cli` for calls to `write_entries` and `record_deny`
- **THEN** each call is in `accept_proposals`

### Requirement: A deny of wrong or purged refuses each rev, a deny of capacity refuses its rev, and a tombstone refuses nothing
A deny of the reason `wrong` or `purged` SHALL have no TTL and SHALL refuse each rev of the identifier. A deny of the reason `capacity` SHALL have a field TTL of 90 days and SHALL refuse the rev that it names. A deny of the reason `tombstone` SHALL have a field TTL of 30 days and SHALL refuse nothing. A curator proposal of the op `restore` SHALL pass a deny.

#### Scenario: Four deny reasons
- **WHEN** a test writes each deny reason with `record_deny`, sends a proposal for each identifier and then sends a curator proposal of the op `restore` for an identifier with a deny
- **THEN** `wrong` and `purged` refuse each rev, `capacity` refuses only its rev, `tombstone` refuses nothing, the TTL of each field is as listed, and the `restore` proposal passes
