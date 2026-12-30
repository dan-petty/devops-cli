# Spec Delta

## ADDED Requirements

### Requirement: A security status takes its color from its member
Status logic in `src/devops_cli` SHALL classify security status using `SecurityStatus` enum members.

#### Scenario: A network reference with a status member
- **WHEN** the network table shows a reference with the text `! Flagged Low Risk` and the status member `SecurityStatus.FLAGGED`
- **THEN** the cell is red, the color of that member, and not green, the color of the words `Low Risk`

## REMOVED Requirements

### Requirement: Status enum
**Reason**: The scenario searched four source files for emoji texts. A status with another text passes that check.
**Migration**: Replaced by "A security status takes its color from its member".
