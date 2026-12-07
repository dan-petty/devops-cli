## ADDED Requirements

### Requirement: Owner-only steps keep a person step even when naming a command
`post_merge_step_kind` SHALL return `PostMergeStepKind.PERSON` when `owner_class_of` matches the question or answer, so refine adds `Pending a person after the merge` and no `Pending an agent after the release` for an owner-only step that names a `devops` command.

#### Scenario: Owner-only step naming a devops command
- **WHEN** refine evaluates a `person` key question whose step names an owner-only class (`releases`, `risk acceptance`, or `config edits` including `devops infra onboard ... --confirm`) and a `devops` command
- **THEN** `post_merge_step_kind` returns `PostMergeStepKind.PERSON` and refine adds `Pending a person after the merge` with no `Pending an agent after the release`.
