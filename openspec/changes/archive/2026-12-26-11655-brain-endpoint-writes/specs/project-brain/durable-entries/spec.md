## MODIFIED Requirements

### Requirement: No step deletes an entry because of its schema
No step of the brain SHALL delete or retire an entry because its `schema` is above the highest that the release reads. A proposal of such a schema SHALL get `refused:schema` and no write.

#### Scenario: Newer schema stays
- **WHEN** a test runs the lifecycle expiry over a stale entry of a newer schema, and sends a proposal of a newer schema
- **THEN** the entry stays as it is, and the proposal gets the refusal `schema`
