# Spec Delta

## REMOVED Requirements

### Requirement: ADR budget headroom
**Reason**: The check cannot fail. The largest entry of the 83 records has 1,068 tokens, the cap is 12,400 tokens, and an ADR body has 1,000 words or fewer.
**Migration**: None. The tests of `fit_to_budget` in `tests/roadmap/test_roadmap_adr.py` keep the behavior for records over the cap.

### Requirement: ADR budget comment parity
**Reason**: The comment was a copy of numbers that a command can count. Its test failed for each correct new record and found no fault.
**Migration**: None. The comment is deleted.
