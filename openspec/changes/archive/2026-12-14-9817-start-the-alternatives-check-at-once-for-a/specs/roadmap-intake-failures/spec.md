## REMOVED Requirements

### Requirement: The refine stamp survives a failed placement

**Reason**: The `refine_due` stamp is gone (#4565, ADR 0049), and no job writes a due mark. A placement of a P0 or a P1 item now wakes the alternatives lane through an internal key, which the requirement "An urgent placement wakes the alternatives lane after the settle time" of `roadmap-scoped-updates` states.

**Migration**: None. No code writes the stamp, and `test_p0_placement_writes_no_refine_due_stamp_even_when_another_placement_fails` proves it.
