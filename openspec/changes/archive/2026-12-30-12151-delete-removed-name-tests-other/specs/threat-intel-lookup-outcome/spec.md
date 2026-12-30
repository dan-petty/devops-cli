# Spec Delta

## REMOVED Requirements

### Requirement: No intel result model defaults to a clean status
**Reason**: Both scenarios asked for the absence of two deleted models. A model with another name and a clean default passes that check.
**Migration**: Replaced by `A lookup result that names no status is refused`.

## ADDED Requirements

### Requirement: A lookup result that names no status is refused
The models package SHALL NOT offer a result model whose fields default to a clean security status.

#### Scenario: A result that no lookup marked
- **WHEN** a producer builds `NetworkReference` with a target only, and `PackageLookupResult` with no field
- **THEN** Pydantic raises a ValidationError that names `security_status` for the first and `status` for the second
