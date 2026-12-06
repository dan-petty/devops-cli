## ADDED Requirements

### Requirement: Stage plan title wins when implement.pr names a stage-plan pull request
`kind_of` SHALL return `DraftKind.STAGE_PLAN` when `implement.pr` equals the pull request number and the pull request title starts with a plan prefix (`docs(spec): plan`, `docs: plan` when `has_spec_scope` is false, or legacy `docs(openspec): plan`).

#### Scenario: Stage plan title wins without stage.pr
- **WHEN** `implement.pr` equals the pull request number, `stage.pr` does not match, and the pull request title starts with `docs(spec): plan`
- **THEN** `kind_of` returns `DraftKind.STAGE_PLAN`

### Requirement: Implement job writes no implement.pr on a stage-plan pull request
`prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted` SHALL NOT write `implement.pr` to the item record while the target pull request carries a stage-plan title.

#### Scenario: Prepared or stopped run keeps implement.pr unset
- **WHEN** an implement run prepares or stops against an open pull request whose title starts with `docs(spec): plan`
- **THEN** the item record leaves `implement.pr` unset
