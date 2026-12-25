# Spec Delta

## MODIFIED Requirements

### Requirement: A retry from a person gives the same head a new fix round
When a comment `implement: retry` clears a stop, the clear SHALL remove the end of the last fix-checks round from the item record, and it SHALL start the count of attempts again for each fix-checks unit of the item that pushed no repair. A continuation, which the Service starts itself, SHALL change no fix-checks key.

#### Scenario: A retry of a stop for a failed check
- **WHEN** the fix-checks unit of a failed check of the head of a draft ended with no repair, its branch holds only commits of the App, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** the next round of the watch row creates the next attempt of that unit, with no implement Job before it and also while the cluster keeps the ended Jobs, and the row makes no second stop before the unit ends

#### Scenario: A retry of a stop for the reviews
- **WHEN** the fix-checks unit for the reviews of the head of a draft ended with no repair, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** after the next implement Job ends at the draft with the same head and the reviews ask for a fix again, the watch row creates the next attempt of that unit

#### Scenario: A retry after a pushed repair
- **WHEN** the item record holds `fix_checks.result` as `repaired`, and the owner comments `implement: retry`
- **THEN** the clear keeps `fix_checks.key`, `fix_checks.result` and that unit

#### Scenario: A continuation
- **WHEN** the Service continues a stop of the kind `job` with no comment of a person
- **THEN** the fix-checks keys of the item record stay as they are

#### Scenario: A retry of a unit that ended for its memory
- **WHEN** the fix-checks unit of a failed check of the head of a draft ended with the outcome `none` and the class `oom`, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** the next round of the watch row creates the next attempt of that unit with no implement Job before it
