## ADDED Requirements

### Requirement: A quoted title names an issue of a trusted account only
When a Dependencies section names an issue by its quoted title, the dependency rule SHALL read the titles of trusted accounts only: an issue of another account SHALL change neither the issue that the title names nor the wait of the item. The rule SHALL be the same for refine, stage, implement, the task job, the tracker reads and the count of stalled items. A number `#N` SHALL name its issue, whoever opened it.

#### Scenario: A copy of an open blocker
- **WHEN** an item names an open issue of the owner by its quoted title, and an account with the association NONE opens an issue with that title, before or after that issue, and intake places it
- **THEN** the item still waits for the issue of the owner

#### Scenario: A copy of a closed blocker
- **WHEN** the issue of the owner is closed and the copy is open
- **THEN** the copy does not hold the item

#### Scenario: A copy of the old title of a renamed blocker
- **WHEN** no issue of a trusted account has the quoted title, and an open issue of an outside account has it
- **THEN** the title names no issue, and the item waits for none

#### Scenario: Two trusted issues with the title
- **WHEN** two open issues of trusted accounts have the quoted title, with or without a copy of an outside account
- **THEN** the title names no issue

#### Scenario: A copy that names the item
- **WHEN** the copy names the item in its own Dependencies section
- **THEN** no job reports a dependency cycle

#### Scenario: The number of the copy
- **WHEN** the Dependencies section names the open copy as `#N`
- **THEN** the item waits for the copy
