## MODIFIED Requirements

### Requirement: A plan with no way forward leaves the implement queue
A Planned item whose merged plan fails `openspec validate` SHALL be left out of the implement job with the reason `implement_left_plan`, and `devops roadmap explain` SHALL give the end of the output of the validation.

#### Scenario: A merged plan with a placeholder task
- **WHEN** the default branch holds the plan of a Planned item that `openspec validate` refuses
- **THEN** `plan_implement` selects no target, and `explain_item` gives the reason
