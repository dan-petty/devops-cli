## REMOVED Requirements

### Requirement: The Service holds no intake lane
**Reason**: The Service has no lanes, so `service_lanes()` is gone (#11135).
**Migration**: None. The requirement "Sweep submits batch intake only when due and deletes an ended unit" holds the row.
