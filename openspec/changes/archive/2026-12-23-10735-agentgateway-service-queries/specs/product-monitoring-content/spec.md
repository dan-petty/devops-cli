## ADDED Requirements

### Requirement: SLO 6 counts the failures that the Gateway answers
The error events of the `brain-mcp-availability` SLO SHALL include each 5xx answer that agentgateway makes for the backend `brain-mcp`, that is an answer with a `reason` other than `Upstream`.

#### Scenario: The Gateway has no healthy backend
- **WHEN** promtool evaluates the rules with as many `NoHealthyBackend` answers with status 503 as answered read calls
- **THEN** the ticket alert `BrainMcpAvailability` fires

#### Scenario: Answers that do not count
- **WHEN** promtool evaluates the rules with 5xx answers of the reason `Upstream`, answers with status 429 of the reason `RateLimit`, and `NoHealthyBackend` answers of another backend
- **THEN** no alert fires
