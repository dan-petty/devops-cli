# Spec Delta

## REMOVED Requirements

### Requirement: Missing lizard invariant names install command
**Reason**: The requirement states the message of a helper that only one test file uses. No product code calls the helper.
**Migration**: `test_review_extra_lizard_is_installed` of `tests/invariants/test_review_extra_present.py` fails with the install command when `lizard` is missing.
