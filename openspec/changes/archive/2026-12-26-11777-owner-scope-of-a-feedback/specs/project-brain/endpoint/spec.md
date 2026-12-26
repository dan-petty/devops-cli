## ADDED Requirements

### Requirement: The tool brain_feedback takes the owner scope
`brain_feedback` SHALL take the optional argument `owner_scope`, with the default false. `repo` SHALL stay required. With `owner_scope` the proposal SHALL go to the scope `owner`, whatever `repo` names.

#### Scenario: Mark of the owner scope
- **WHEN** a workstation sends each op with `owner_scope` and the name of a repository to the endpoint
- **THEN** the store gets one proposal in the scope `owner` and none in the scope of the repository
