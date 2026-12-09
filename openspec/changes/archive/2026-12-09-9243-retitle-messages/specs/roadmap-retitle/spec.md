## MODIFIED Requirements

### Requirement: The stage reason names the unlisted title type
For a title whose type is not in `CONST_BRANCH_TYPES`, the reason of the stage job and of the implement job SHALL name the type and `devops roadmap step retitle`, with the corrected title when the type has a correction. For a title with no type, the reason SHALL NOT name the retitle job, because the job does not select that title.

#### Scenario: A security title
- **WHEN** the stage job leaves out an item titled `security(ssh): verify node host keys`
- **THEN** the report line names `security` and `fix(security): verify node host keys`

#### Scenario: A type with no correction
- **WHEN** the stage job leaves out an item titled `wip: no type`
- **THEN** the report line names `wip` and says that `devops roadmap step retitle` marks the title as a fault

#### Scenario: A title with no type
- **WHEN** the stage job leaves out an item titled `The board is slow`
- **THEN** the report line says "The title has no Conventional Commit type, so the branch has no type." and does not name the retitle job
