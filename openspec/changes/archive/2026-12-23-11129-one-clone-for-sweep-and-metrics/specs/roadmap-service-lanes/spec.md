## REMOVED Requirements

### Requirement: The start removes the state of lanes that the Service does not run
**Reason**: #10978 deleted the code of this rule (`retire_lane_state`) with the lane workers. The rule names the folder `clone`, which is now the one clone of the sweep, the metrics job and the cleanup.
**Migration**: None. The start of the Service removes no clone.
