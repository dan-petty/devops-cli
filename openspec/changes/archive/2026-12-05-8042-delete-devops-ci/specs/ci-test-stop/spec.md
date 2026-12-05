## REMOVED Requirements

### Requirement: Each stop signal cancels the run
**Reason**: The stop of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: pytest and make stop their own children.

### Requirement: A second stop signal cannot skip the SIGKILL
**Reason**: The stop of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: pytest and make stop their own children.
