# Spec Delta

## REMOVED Requirements

### Requirement: Telemetry series budget
**Reason**: The requirement asks for a copy of five numbers and a date in a document. Its test read the copy only, so it found no process above a budget.
**Migration**: None. The requirements `Primed label sets and created series suppression`, `Alert on a Service pod above the series budget` and `The row series of a sweep pod stay inside the series budget` hold the limits that a test or an alert checks.
