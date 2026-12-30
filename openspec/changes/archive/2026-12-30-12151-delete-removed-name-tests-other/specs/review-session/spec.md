# Spec Delta

## MODIFIED Requirements

### Requirement: No lifecycle write
Session publication MUST NOT write a bucket lifecycle configuration.

#### Scenario: No lifecycle write
- **WHEN** the session publisher uploads the two files of a session with the in-memory store client
- **THEN** the client records two `PutObject` calls to the bucket `cache`, and no other call
