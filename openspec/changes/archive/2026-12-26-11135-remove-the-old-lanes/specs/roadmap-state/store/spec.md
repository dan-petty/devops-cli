## REMOVED Requirements

### Requirement: A new Service pod reports ready only after it reads the sentinel or holds the rows Lease
**Reason**: The start gate is retired with its alert (ADR 0068, #11135). The router runs no rows, and each job reads the sentinel itself.
**Migration**: None. `require_sentinel` ends a job on a store with no sentinel.

### Requirement: The start gate line names the condition that opened it
**Reason**: The start gate is retired with its alert (ADR 0068, #11135). The router runs no rows, and each job reads the sentinel itself.
**Migration**: None.
