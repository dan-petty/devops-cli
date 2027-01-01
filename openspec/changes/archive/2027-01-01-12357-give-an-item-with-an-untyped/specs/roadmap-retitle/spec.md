## MODIFIED Requirements

### Requirement: Rule faults
The `retitle` sweep step SHALL evaluate open items against title-length (`title_length`), unlisted-type (`unlisted_type`), missing-type (`missing_type`), and `.github/ISSUE_TEMPLATE/` required-section (`missing_section:<label>`) rules with no model call and no pod, SHALL record `retitle.fault` for items breaking rules, SHALL clear `retitle.fault` when clean, SHALL write `retitle.skipped` on person-edited titles (#4620), and SHALL log `fault`, `clear`, or `skipped` under `RoadmapJob.RETITLE`.

#### Scenario: Table of rule cases
- **WHEN** `run_retitle_step` evaluates items with an over-60-character summary, an unlisted type, an untyped title, a missing required issue-form section, and a valid item
- **THEN** the first four receive `retitle.fault` naming each broken rule, the untyped title receives `missing_type`, and the valid item receives no fault

### Requirement: The stage reason names the unlisted title type
For a title whose type is not in `CONST_BRANCH_TYPES`, the reason of the stage job and of the implement job SHALL name the type and `devops roadmap step retitle`, with the corrected title when the type has a correction. For a title with no type, the reason SHALL say that the title has no Conventional Commit type so the branch has no type, and SHALL NOT name the retitle job.

#### Scenario: A security title
- **WHEN** the stage job leaves out an item titled `security(ssh): verify node host keys`
- **THEN** the report line names `security` and `fix(security): verify node host keys`

#### Scenario: A type with no correction
- **WHEN** the stage job leaves out an item titled `wip: no type`
- **THEN** the report line names `wip` and says that `devops roadmap step retitle` marks the title as a fault

#### Scenario: A title with no type
- **WHEN** the stage job leaves out an item titled `The board is slow`
- **THEN** the report line says "The title has no Conventional Commit type, so the branch has no type." and does not name the retitle job

## ADDED Requirements

### Requirement: Retitle records missing_type for an untyped title
The `retitle` sweep step SHALL record the fault `missing_type` for an open item whose title has no Conventional Commit type and no word in the position of a type.

#### Scenario: Open item with an untyped title
- **WHEN** a test runs the `retitle` step on an open item titled `The effects table shows an issue number as 7,001`
- **THEN** the item record holds the fault `missing_type`

### Requirement: Retitle ignores an unlisted type word
The `retitle` sweep step SHALL NOT record the fault `missing_type` when the title has a word in the position of a type, including a type that `CONST_BRANCH_TYPES` does not list.

#### Scenario: Title with an unlisted type word
- **WHEN** a test runs the `retitle` step on an open item titled `security(ssh): rotate the host key`
- **THEN** the item record holds `unlisted_type` and no `missing_type`

### Requirement: Retitle keeps a person's title for a missing type
The `retitle` sweep step SHALL NOT record the fault `missing_type` and SHALL keep the title when the last change to the title was by a person.

#### Scenario: Person-edited untyped title
- **WHEN** a test runs the `retitle` step on an open item whose untyped title matches the skip hash of a person edit
- **THEN** the title stays unchanged, the result is `skipped`, and the record holds no `missing_type` fault

### Requirement: Retitle keeps a parent tracker
The `retitle` sweep step SHALL NOT record the fault `missing_type` and SHALL keep the title for a parent tracker.

#### Scenario: Parent tracker with an untyped title
- **WHEN** a test runs the `retitle` step on an open parent tracker with an untyped title and on another open item with an untyped title
- **THEN** the parent tracker keeps its title and holds no `missing_type` fault, and the other item holds the `missing_type` fault

### Requirement: An untyped title makes the retitle job due
The due-job rules and `devops roadmap explain` SHALL name the `retitle` job as due for an open item whose title has no Conventional Commit type and no word in the position of a type, unless its skip mark matches its current state.

#### Scenario: Due job for an untyped title
- **WHEN** the due jobs are evaluated for an open item titled `The effects table shows an issue number as 7,001` with no skip mark
- **THEN** `retitle` is one of the due jobs

### Requirement: Intake rewrites a missing-type title from labels
Intake SHALL write a title for a placed open item with the `missing_type` fault, using the `type/*` label for the type and the `scope/*` label for the scope. The labels `type/bug`, `type/feature` and `type/infra` SHALL give `fix`, `feat` and `build`. The summary SHALL be the old title when it has at most `SUMMARY_MAX_CHARS` characters.

#### Scenario: Bug item with a scope and a short title
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, label `scope/roadmap`, and the title `The effects table shows an issue number as 7,001`
- **THEN** intake sets the title to `fix(roadmap): the effects table shows an issue number as 7,001`

### Requirement: Intake lowercases the first word of a missing-type summary
When the first word of the old title has one capital letter at its start and at least two letters, intake SHALL write the first letter of the summary in lower case. Intake SHALL keep a word such as `SLO`, `GitHub` or `A11y` as it is.

#### Scenario: A first word with one capital letter
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, and the title `The effects table is slow`
- **THEN** intake sets the title to `fix: the effects table is slow`

#### Scenario: A first word with more than one capital letter or a digit
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/bug`, and the title `A11y labels are wrong`
- **THEN** intake sets the title to `fix: A11y labels are wrong`

### Requirement: Intake maps a feature label and writes no empty scope
Intake SHALL map the `type/feature` label to `feat` and SHALL write no scope when the item has no `scope/*` label.

#### Scenario: Feature item with no scope label
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, label `type/feature`, no `scope/*` label, and the title `add the new report`
- **THEN** intake sets the title to `feat: add the new report` with no scope

### Requirement: Intake keeps a title with no type label
Intake SHALL keep the title and the `missing_type` fault when the placed item has no `type/*` label.

#### Scenario: Item with no type label
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault and no `type/*` label, beside a placed item with the fault and label `type/bug`
- **THEN** the item without a type label keeps its title and the `missing_type` fault, and the item with label `type/bug` receives a rewritten title

### Requirement: Intake uses the triage summary for a long title
When the old title has more than `SUMMARY_MAX_CHARS` characters, intake SHALL use the `title_summary` from its triage call as the summary.

#### Scenario: Long missing-type title
- **WHEN** a test runs intake on a placed open item with the `missing_type` fault, a title longer than 60 characters, label `type/bug`, and a triage reply with `title_summary` `short summary`
- **THEN** intake sets the title to `fix: short summary`

### Requirement: Stage job accepts the rewritten title after one sweep
After one sweep of `retitle` and intake, the stage job SHALL take an item whose title was the reproduction title.

#### Scenario: Sweep fixes an item with the reproduction title
- **WHEN** a test runs the `retitle` step and intake on an open Ready item titled `The effects table shows an issue number as 7,001` with label `type/bug`, then checks the stage job title guard
- **THEN** the title gains the `fix` type, which the stage job accepts, and the stage selection does not leave the item out for its title type
