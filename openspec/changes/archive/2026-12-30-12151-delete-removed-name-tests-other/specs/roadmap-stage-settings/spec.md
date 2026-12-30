# Spec Delta

## REMOVED Requirements

### Requirement: The stage settings drop step_tokens
**Reason**: The requirement asked for the absence of a deleted field and of its name in four folders. Only the load of an old config file is behavior.
**Migration**: Replaced by `A stale step_tokens key does not stop the load`.

## ADDED Requirements

### Requirement: A stale step_tokens key does not stop the load
The settings SHALL load when a config file still holds `roadmap.stage.step_tokens`, and SHALL ignore that key.

#### Scenario: A config file with a stale key
- **WHEN** a config file holds `roadmap.stage.step_tokens`
- **THEN** the settings load without error
