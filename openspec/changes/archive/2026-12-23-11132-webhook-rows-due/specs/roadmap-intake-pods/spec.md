## MODIFIED Requirements

### Requirement: The Service holds no intake lane and keeps the shared scoped queue
`service_lanes()` SHALL hold no lane named `intake`. `ServiceManager.enqueue_scoped` and `RepoWorker._pending_scoped` SHALL stay until #11135 removes them.

#### Scenario: Lanes and queue after the change
- **WHEN** a test reads `service_lanes()` and a `RepoWorker`
- **THEN** no lane is named `intake`, the row `intake` runs in the lane `retitle`, and the worker holds `_pending_scoped`
