# Spec Delta

## ADDED Requirements

### Requirement: Bad ignore line keeps the good lines

Evaluation of an ignore file SHALL compile each pattern line on its own with `pathspec`, so one invalid line is skipped with a debug record and the other lines still apply. An ignore file with no valid pattern SHALL ignore nothing.

#### Scenario: Ignore file with the bad line `!`
- **WHEN** the test compiles an ignore file with `*.log` and the line `!` and evaluates `a.log` and `a.py`
- **THEN** `a.log` is ignored, `a.py` is not ignored, and the bad line is skipped.
