## ADDED Requirements

### Requirement: A retry from a person gives the same head a new fix round
When a comment `implement: retry` clears a stop, the clear SHALL remove the end of the last fix-checks round from the item record, and it SHALL start the count of attempts again for each fix-checks unit of the item that pushed no repair. A continuation, which the Service starts itself, SHALL change no fix-checks key.

#### Scenario: A retry of a stop at the pull request
- **WHEN** the fix-checks unit of the head of a draft ended with no repair, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** after the next implement Job ends at the draft with the same head, the watch row creates the next attempt of that unit, also while the cluster keeps the ended Jobs, and makes no second stop before that attempt ends

#### Scenario: A retry after a pushed repair
- **WHEN** the item record holds `fix_checks.result` as `repaired`, and the owner comments `implement: retry`
- **THEN** the clear keeps `fix_checks.key`, `fix_checks.result` and that unit

#### Scenario: A continuation
- **WHEN** the Service continues a stop of the kind `job` with no comment of a person
- **THEN** the fix-checks keys of the item record stay as they are
