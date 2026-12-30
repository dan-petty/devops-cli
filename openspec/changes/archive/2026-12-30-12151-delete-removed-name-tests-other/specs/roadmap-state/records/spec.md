# Spec Delta

## REMOVED Requirements

### Requirement: No due marks or legacy file helpers in roadmap.run
**Reason**: The requirement holds only names that the code no longer has. A check of their absence fails only when somebody writes the same name again, and the same fault with another name passes.
**Migration**: None. `Cache-key stores for schedules, intake records, and release ledgers` holds where the state is, and `tests/roadmap/test_roadmap_state_stores.py` tests the stores.
