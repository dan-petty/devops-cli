## ADDED Requirements

### Requirement: A latency that holds failed requests says so
`ServiceSpec` SHALL take the boolean field `latency_holds_failed`, `false` by default. With `true`, the title and the description of the latency panel SHALL NOT say that the requests succeeded, and the description SHALL say that failed requests are included.

#### Scenario: A histogram of each command
- **WHEN** a spec sets `latency_holds_failed`
- **THEN** the latency panel title holds no "successful"
