# Spec Delta

## REMOVED Requirements

### Requirement: Four arm definitions
**Reason**: The check compared two constants with their own literals. No program reads the two constants.
**Migration**: None. The score of an arm takes only the four names of `ArmName`, and the requirement "A/A floor and keep-or-delete rule" keeps the decision for each arm.
