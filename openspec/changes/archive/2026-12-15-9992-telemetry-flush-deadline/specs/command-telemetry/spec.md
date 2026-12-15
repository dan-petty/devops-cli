## ADDED Requirements

### Requirement: OTelTelemetryClient.flush enforces one shared monotonic deadline

`OTelTelemetryClient.flush(timeout)` SHALL measure one monotonic deadline of `timeout` seconds from its call and SHALL apply the remaining time to `_flush_lock` acquisition, library span flush, tracer provider `force_flush`, logger provider `force_flush`, and pending export future waits. When a provider `force_flush` ignores its `timeout_millis` argument, `flush(timeout)` SHALL still return at its deadline and SHALL skip later waits whose remaining budget is zero or less.

#### Scenario: Another thread holds the flush lock past timeout
- **WHEN** another thread holds `_flush_lock` for longer than `timeout` and a caller invokes `client.flush(timeout)`
- **THEN** `client.flush(timeout)` returns once the `timeout` deadline elapses without blocking unbounded on `_flush_lock`

#### Scenario: A provider force_flush ignores timeout_millis
- **WHEN** a tracer provider's `force_flush` blocks past `timeout` without honoring `timeout_millis`
- **THEN** `client.flush(timeout)` returns at its deadline
- **AND** it does not start the subsequent logger provider `force_flush` after the deadline expires

#### Scenario: Sequential flush steps share the remaining budget
- **WHEN** the tracer provider `force_flush` consumes part of `timeout` before pending export futures are awaited
- **THEN** `wait_futures` receives only the remaining monotonic budget rather than the full `timeout`
