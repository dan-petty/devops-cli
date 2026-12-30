# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: The map holds no issue number and no gap table`
- TO: `### Requirement: The map holds no issue number`

## MODIFIED Requirements

### Requirement: The map holds no issue number
The row-check map MUST hold no issue number.

#### Scenario: An issue number in the map
- **WHEN** A test scans each row-check map entry for an issue reference.
- **THEN** No entry holds an issue reference.
