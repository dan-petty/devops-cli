## ADDED Requirements

### Requirement: The client finds a store that is down behind other lines
The client SHALL see that the store behind the endpoint is down also when the server puts other lines before that error, and its text SHALL start at the error.

#### Scenario: A log line before the error
- **WHEN** a command of the server prints a log line and then the error of a store that is down, and a test runs each write command
- **THEN** each command exits 1 and names the store of the brain endpoint as unavailable
