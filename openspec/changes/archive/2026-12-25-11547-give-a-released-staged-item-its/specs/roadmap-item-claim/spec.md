# Spec Delta

## MODIFIED Requirements

### Requirement: A claim records the Status it replaces
The claim of an agent SHALL record the Status that the Item held before the claim under the record key `claim.replaced_status`, in the same write that sets In Progress. The write that sets `owner/agent` SHALL clear the value that an earlier claim recorded.

#### Scenario: A claim of a Planned Item
- **WHEN** An agent claims an open Item that holds `status/planned`, and the claim sets In Progress.
- **THEN** The job record holds `Planned` under `claim.replaced_status` and the Item holds `status/in-progress`.

#### Scenario: A claim of an Item with no Status
- **WHEN** An agent claims an open Item that holds no `status/*` label, and the claim sets In Progress.
- **THEN** The job record holds no `claim.replaced_status` and the Item holds `status/in-progress`.

#### Scenario: A claim of an Item that is already In Progress
- **WHEN** The record of an Item holds `Ready` under `claim.replaced_status` from an earlier claim, the Item holds `status/in-progress` with no owner, and an agent claims it.
- **THEN** The job record holds no value under `claim.replaced_status`, and a release judges the open pull requests of the Item by In Progress.

### Requirement: A release of an agent claim restores the Status
`devops roadmap release <issue>` SHALL write the Status that the facts of the Item give after it clears an `owner/agent` claim of an open Item whose Status label and job record both hold In Progress: Planned when `claim.replaced_status` is Planned, In Progress while a Job holds the Item or an open pull request works on it by the work rule of the Status sweep, New when `claim.replaced_status` is New with no active Job and no such pull request, and Ready otherwise.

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

#### Scenario: A released staged Item in Ready
- **WHEN** A staged Item holds `status/ready`, its record names an open plan draft, an agent claims it so the Status moves to In Progress with `claim.replaced_status` Ready, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label, and the start check of `devops roadmap implement` returns without raising.

#### Scenario: A released staged Item in Planned
- **WHEN** A staged Item holds `status/planned`, its record names an open plan draft, an agent claims it so the Status moves to In Progress with `claim.replaced_status` Planned, no other pull request works on it and no Job holds it, and a person releases the claim.
- **THEN** The Item holds `status/planned` and no `owner/*` label.

#### Scenario: A released staged Item with another open pull request
- **WHEN** A staged Item holds In Progress from an agent claim, its record names an open plan draft, a second open pull request whose branch names the Item is open, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released staged Item whose plan draft is its delivery pull request
- **WHEN** A staged Item holds In Progress before an agent claims it, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, `implement.result` is empty or `drafted`, and a person releases the claim.
- **THEN** The Item holds `status/in-progress` and no `owner/*` label.

#### Scenario: A released staged Item whose run yielded to the claim
- **WHEN** A staged Item holds In Progress before an agent claims it, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, its implement run ends with `implement.result` `yielded`, and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.

#### Scenario: A released waiting Item whose Job stopped on the plan branch
- **WHEN** A staged Item holds `status/ready`, `stage.branch` and `implement.branch` of its record hold the branch of its only open pull request, an agent claims it and a person releases the claim.
- **THEN** The Item holds `status/ready` and no `owner/*` label.
