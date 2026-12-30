# Spec Delta

## REMOVED Requirements

### Requirement: No character cap cuts a refine failure
**Reason**: The only scenario asked for the absence of two deleted constants. A cap with another name passes that check.
**Migration**: Replaced by `The whole text of a refine failure stays`.

## ADDED Requirements

### Requirement: The whole text of a refine failure stays
The refine code MUST NOT cut the text of a failure or of the review findings with a fixed character cap.

#### Scenario: A long open question
- **WHEN** a round leaves open a question of more than 500 characters, and its searches found no source
- **THEN** `refine.failure` holds the whole question and ends with the searches
