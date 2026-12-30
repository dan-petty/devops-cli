# Spec Delta

## REMOVED Requirements

### Requirement: Every numeric limit of the roadmap jobs has a class
**Reason**: The requirement also asked for a list of removed names and a scenario that each one stays absent. The same limit with another name passes that check.
**Migration**: Replaced by `Each numeric limit of the roadmap jobs has a class and a reason`.

## ADDED Requirements

### Requirement: Each numeric limit of the roadmap jobs has a class and a reason
Each numeric value named `CONST_ROADMAP_*` in `config/constants.py` or `DEFAULT_ROADMAP_*` in `config/defaults.py` SHALL have one entry in the table of `tests/roadmap/test_roadmap_limit_classes.py`, with a class and a reason. The classes are `raised`, `guard`, `window`, `setting`, `kept` and `other`.

#### Scenario: A limit with no class
- **WHEN** a numeric `CONST_ROADMAP_*` value is added and the table has no entry for it
- **THEN** the test fails and names the limit

#### Scenario: An entry for a limit that is gone
- **WHEN** the table names a limit that no module defines
- **THEN** the test fails and names the entry
