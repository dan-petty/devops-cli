## REMOVED Requirements

### Requirement: Check the title and the body before the write
**Reason**: The check `Semantic PR title` judges each title, and no rule judges the text of a body before the write.
**Migration**: "A type that ships runtime code" keeps the one change of a title. `build_body` and the plan form judge the bodies that the jobs build.

## MODIFIED Requirements

### Requirement: A type that ships runtime code
The open step SHALL write a type that release-please shows when the diff of the head changes runtime code under a type that `release-please-config.json` hides: `feat` when the diff adds a runtime file, else `fix`. It SHALL use the rule of the release check of the job `Semantic PR title`. A title that the new type makes longer than 72 characters SHALL lose its scope. The step SHALL change no other part of a title.

#### Scenario: A test item changes runtime code
- **WHEN** the title has the type `test` and the diff of the head changes a file under `src/devops_cli/`
- **THEN** the step writes the title with the type `fix`, and the release check accepts the title

#### Scenario: A test item adds a runtime module
- **WHEN** the title has the type `test` and the diff of the head adds a file under `src/devops_cli/`
- **THEN** the step writes the title with the type `feat`

#### Scenario: A shown type
- **WHEN** release-please shows the type of the title
- **THEN** the step keeps the type and reads no diff

#### Scenario: A longer type drops the scope
- **WHEN** a title of 72 characters gets a longer type
- **THEN** the step writes the title with no scope and the whole summary
