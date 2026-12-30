# Spec Delta

## REMOVED Requirements

### Requirement: One copy of each test digest
**Reason**: The check reads the text of a test file. It finds no fault of the command.
**Migration**: None. The tests of the command read their digests from `tests/fixtures/image_pins/digests.yaml`.
