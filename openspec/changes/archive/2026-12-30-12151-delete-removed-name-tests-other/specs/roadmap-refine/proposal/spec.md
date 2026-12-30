# Spec Delta

## REMOVED Requirements

### Requirement: No character cap cuts a refine failure
**Reason**: The only scenario asked for the absence of two deleted constants. A cap with another name passes that check.
**Migration**: Replaced by `The whole text of a refine failure stays`.

### Requirement: The refine rules date advances for post-merge handling
**Reason**: The scenario compared a constant with a past date. Each later change of the rules moves the constant, so the comparison finds no fault.
**Migration**: The requirements `A person wait that older rules set gets one new look` and `A blocked wait that older rules set gets one new look` of `roadmap-refine/waits` keep the behavior.

### Requirement: The refine rules date advances for fact and decision checks
**Reason**: The scenario compared the same constant with a later past date.
**Migration**: The requirement `A job failure at the try limit waits on a body edit` keeps the behavior: a failed record of older rules gets a new round.

## ADDED Requirements

### Requirement: The whole text of a refine failure stays
The refine code MUST NOT cut the text of a failure or of the review findings with a fixed character cap.

#### Scenario: A long open question
- **WHEN** a round leaves open a question of more than 500 characters, and its searches found no source
- **THEN** `refine.failure` holds the whole question and ends with the searches
