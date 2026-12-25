# Spec Delta

## ADDED Requirements

### Requirement: Bad ignore line keeps the good lines

The evaluation of an ignore file SHALL skip each line that `pathspec` cannot compile, with a debug record, whatever the class of the error is. The other lines SHALL still apply, in their order. An ignore file with no valid line SHALL ignore nothing. An ignore file that the engine refuses as a whole SHALL ignore nothing, and the other ignore files SHALL still apply.

#### Scenario: Ignore file with the bad line `!`
- **WHEN** an ignore file holds `*.log`, then a bad line (`!`, `[z-a]` or `[[:digit:]]`), then `!keep.log`
- **THEN** `a.log` is ignored, and `keep.log` and `a.py` are not ignored

#### Scenario: Ignore file that the engine refuses as a whole
- **WHEN** the root ignore file holds `*.foo`, and the ignore file of the folder `d` holds more lines than the engine compiles
- **THEN** `d/a.foo` is ignored, and `is_ignored` raises no error
