# Spec Delta

## ADDED Requirements

### Requirement: Price file keeps good overrides

Loading the persisted price override file SHALL keep each valid price override and SHALL log a warning that names each bad entry: a value that is not an object or that fails price validation. An unreadable file or invalid JSON SHALL log a warning naming the file and SHALL keep the overrides already loaded, not clear them.

#### Scenario: Price file with one bad entry
- **WHEN** the test loads a price file with one valid entry and one bad entry
- **THEN** the valid entry stays in the overrides and a warning names the bad entry, and the valid override prices its model.
