## ADDED Requirements

### Requirement: An address that cannot be read is an action text
A web address that the URL parser refuses SHALL count as a URL whose host is not in `roadmap.brain.url_hosts`, and `gate_text` SHALL raise no error for it.

#### Scenario: A placeholder in the place of the host
- **WHEN** `gate_text` evaluates a text with `https://[your-host]:80`
- **THEN** it refuses a `job` record with `action` and sets `action=True` on a `workstation` record
