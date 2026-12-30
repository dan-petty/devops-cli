# Spec Delta

## ADDED Requirements

### Requirement: The review schemas show each field and read the old key persona
`Finding` and `ReviewResult` SHALL NOT use `SkipJsonSchema`, so the JSON schema of each one holds each of its fields. `SavedFinding` SHALL read `producer` from the key `persona` of an old session.

#### Scenario: The fields of the two schemas
- **WHEN** a test reads the fields of `Finding` and of `ReviewResult`
- **THEN** no field has a `SkipJsonSchema` annotation

#### Scenario: A finding of an old session
- **WHEN** a saved finding holds the key `persona` with the value `devsecops` and no key `producer`
- **THEN** the loaded finding has the producer `devsecops`

## REMOVED Requirements

### Requirement: Review modules remove leftover multi-persona stage code and docstrings
**Reason**: Most parts asked that deleted names and old words of docstrings stay absent. No program reads the docstrings.
**Migration**: Replaced by "The review schemas show each field and read the old key persona".
