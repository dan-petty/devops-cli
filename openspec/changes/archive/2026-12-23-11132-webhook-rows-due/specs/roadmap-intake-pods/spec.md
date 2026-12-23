## ADDED Requirements

### Requirement: The Service holds no intake lane
`service_lanes()` SHALL hold no lane named `intake`, and the row `intake` SHALL be in the lane `retitle`.

#### Scenario: The lanes of the Service
- **WHEN** a test reads `service_lanes()`
- **THEN** no lane is named `intake`, and the lane `retitle` holds the row `intake`

## REMOVED Requirements

### Requirement: The Service holds no intake lane and keeps the shared scoped queue
**Reason**: `RepoWorker` is gone (#10994), and `ServiceManager.enqueue_scoped` had no caller (#11132).
**Migration**: The requirement `The Service holds no intake lane`.
