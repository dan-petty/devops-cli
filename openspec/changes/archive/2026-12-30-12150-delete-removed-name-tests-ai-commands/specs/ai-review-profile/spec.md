# Spec Delta

## REMOVED Requirements

### Requirement: Profile holds no conventions digest
**Reason**: It demanded the absence of a field of the profile. A field with another name passes that check.
**Migration**: The requirement "An old profile file loads" keeps the behavior.

## ADDED Requirements

### Requirement: An old profile file loads
The load of a saved `profile.json` SHALL ignore a field that the review profile does not define, such as `conventions_digest`.

#### Scenario: A profile file with a removed field
- **WHEN** a test loads a saved `profile.json` that still holds `conventions_digest`
- **THEN** the saved file loads without error, and the profile holds the session ID of the file
