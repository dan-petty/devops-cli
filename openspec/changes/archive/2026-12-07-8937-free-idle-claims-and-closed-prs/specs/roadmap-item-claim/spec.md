# Delta Specification: roadmap-item-claim (#8937)

## MODIFIED Requirements

### Requirement: A release of an agent claim restores the Status
`devops roadmap release <issue>` SHALL write the Status that the facts of the Item give after it clears an `owner/agent` claim of an open Item whose Status label and job record both hold In Progress: Planned when the plan is merged, In Progress while a Job holds the Item or an open pull request names it, New when `claim.replaced_status` is New with no active Job and no open pull request, and Ready otherwise.

#### Scenario: A released Planned Item
- **WHEN** An Item holds `status/planned` with no owner, no Job and no open pull request, an agent claims it and a person releases the claim.
- **THEN** The Item holds no `owner/*` label and `status/planned`, and the start check of `devops roadmap implement` returns without raising.

#### Scenario: A released Item with no merged plan
- **WHEN** An Item holds In Progress from an agent claim, its plan is not merged, no Job holds it and no open pull request names it, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.

#### Scenario: A released New Item
- **WHEN** An Item holds `status/new`, an agent claims it so `claim.replaced_status` is `New` and the Status moves to In Progress, no Job holds it and no open pull request names it, and the claim is released.
- **THEN** The Item holds `status/new` and no `owner/*` label.

#### Scenario: A released Item with an open pull request
- **WHEN** An Item holds In Progress from an agent claim and an open pull request names it, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released Item with a running Job
- **WHEN** An Item holds In Progress from an agent claim and a Job holds it, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.
