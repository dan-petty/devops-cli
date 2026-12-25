# Spec Delta

## ADDED Requirements

### Requirement: Bad ignore line keeps the good lines

The evaluation of an ignore file SHALL skip each line that `pathspec` cannot compile, with a debug record, whatever the class of the error is. The other lines SHALL still apply, in their order. An ignore file with no valid line SHALL ignore nothing.

#### Scenario: Ignore file with the bad line `!`
- **WHEN** an ignore file holds `*.log`, then a bad line (`!`, `[z-a]` or `[[:digit:]]`), then `!keep.log`
- **THEN** `a.log` is ignored, and `keep.log` and `a.py` are not ignored
