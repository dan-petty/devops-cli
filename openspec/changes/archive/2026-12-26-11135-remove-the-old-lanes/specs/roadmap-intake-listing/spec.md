## REMOVED Requirements

### Requirement: A delivery that says that an issue left drops its record in each lane
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: The requirement "A number that is no issue of the repository leaves the listing" drops the record when a job reads the number.
