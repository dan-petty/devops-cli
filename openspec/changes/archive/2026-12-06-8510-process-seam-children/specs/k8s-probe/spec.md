## ADDED Requirements

### Requirement: The forward of a probe ends with terminate, wait and kill

The forward that `forward_service` starts SHALL end when the block ends. The block SHALL send SIGTERM to the forward alone with `terminate`. It SHALL wait `DEFAULT_CHILD_STOP_GRACE_SECONDS` for the forward. It SHALL send SIGKILL with `kill` when the forward still runs.

#### Scenario: Forward that ends on SIGTERM

- **WHEN** the block ends in a test and the forward ends on SIGTERM
- **THEN** the forward records `terminate` and `wait`, and no signal goes to a process group

#### Scenario: Forward that ignores SIGTERM

- **WHEN** the block ends in a test and the forward ignores SIGTERM
- **THEN** the forward records `terminate`, `wait`, `kill` and `wait`
