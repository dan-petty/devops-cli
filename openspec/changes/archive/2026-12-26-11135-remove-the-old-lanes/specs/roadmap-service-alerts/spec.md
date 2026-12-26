## REMOVED Requirements

### Requirement: A held roadmap Service rollout alerts at five minutes
**Reason**: The start gate is retired with its alert (ADR 0068, #11135). The router runs no rows, and each job reads the sentinel itself.
**Migration**: None. The alert `RoadmapServiceUnavailable` finds a pod that does not get ready.
