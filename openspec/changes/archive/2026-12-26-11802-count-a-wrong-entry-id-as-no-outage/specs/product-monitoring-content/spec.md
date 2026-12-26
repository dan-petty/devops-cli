## ADDED Requirements

### Requirement: SLO 6 counts no mistake of a client
The error events of the `brain-mcp-availability` SLO SHALL include the read calls with the outcome `unavailable` or `error`, and SHALL NOT include a call with the outcome `missing` or `refused`. Each read call SHALL be a valid event.

#### Scenario: Wrong ids and wrong arguments
- **WHEN** promtool evaluates the rules with half of the read calls as `missing` or `refused`
- **THEN** no alert fires

#### Scenario: An outage between wrong ids
- **WHEN** promtool evaluates the rules with 19 calls as `missing` for each call as `error`
- **THEN** the ticket alert `BrainMcpAvailability` fires
