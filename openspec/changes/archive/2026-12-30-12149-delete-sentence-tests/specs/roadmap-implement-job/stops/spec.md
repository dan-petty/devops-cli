# Spec Delta

## REMOVED Requirements

### Requirement: No digest clear name stays in the tree
**Reason**: The requirement asks only that removed names stay absent. The search finds no fault of the Service.
**Migration**: None. The change that removed the names ran the search one time as its proof. `tests/roadmap/test_roadmap_stop_clear.py` checks that a stop comment names `implement: retry`, the command that clears the stop.
