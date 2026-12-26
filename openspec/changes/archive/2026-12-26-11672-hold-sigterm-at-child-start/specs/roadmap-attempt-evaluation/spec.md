## MODIFIED Requirements

### Requirement: Attempt kill handler holds SIGINT while stopping seam children
`_raise_killed` SHALL hold `SIGINT` with `SignalHold` while running `_stop_seam_children(signal.SIGTERM)` and restore the previous `SIGINT` handler before raising `AttemptKilled`, so a `Ctrl+C` during teardown does not cut child cleanup short.

#### Scenario: SIGINT during SIGTERM attempt stop does not abort child cleanup
- **WHEN** `SIGINT` arrives while `_raise_killed` runs `stop_children(signal.SIGTERM)` inside `sigterm_raises()`
- **THEN** `stop_children` runs to completion, the previous `SIGINT` handler is restored, and `AttemptKilled` is raised
