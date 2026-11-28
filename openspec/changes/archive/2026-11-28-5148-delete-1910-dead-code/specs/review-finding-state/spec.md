# Delta Specification: review-finding-state

## REMOVED Requirements

### Requirement: Lifecycle state transitions allow CONFIRMED to OPEN
**Reason**: Removed unused transition table `_VALID_TRANSITIONS` and `can_transition` helper from `src/devops_cli/review/state.py` (#5148).
**Migration**: Finding lifecycle invariants are enforced directly by `assert_finding_state_invariants`.
