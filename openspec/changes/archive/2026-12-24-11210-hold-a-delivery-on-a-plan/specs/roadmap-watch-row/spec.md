## MODIFIED Requirements

### Requirement: The row turns off an armed auto-merge of a held pull request

For each open pull request of an item whose title is not a plan and whose change folder holds an unfinished step before the merge, the row `watch` SHALL turn off auto-merge when the pull request has it armed, and SHALL make no merge request. The row SHALL identify a plan pull request by its title, as `devops pr check-readiness` does (`docs(spec): plan #<issue> <summary>`), and not by the item record. It SHALL read the gate again on each round while the pull request has auto-merge armed.

#### Scenario: An armed auto-merge is turned off

- **WHEN** a round reads an open delivery pull request of an item whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation for the node id of the pull request, posts one comment that names the step, and sends no `mergePullRequest` request

#### Scenario: Delivery on a recorded plan pull request

- **WHEN** a round reads an open pull request whose title does not name a plan, whose item record names the pull request and branch as its plan, whose change holds the unfinished step `Run the live move`, and which has auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation, posts one comment that names `Run the live move`, and sends no `mergePullRequest` request

#### Scenario: Delivery without a plan record

- **WHEN** a round reads an open delivery pull request whose item has no plan record, whose change holds an unfinished step before the merge, and which has auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation, posts one comment that names the step, and sends no `mergePullRequest` request

#### Scenario: A plan pull request

- **WHEN** a round reads the plan pull request of an item whose title is `docs(spec): plan #1 the change`, whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends no mutation and posts no comment

#### Scenario: The gates agree

- **WHEN** the watch row and `devops pr check-readiness` judge the same pull request title and item record, once with a delivery title and once with a title `docs(spec): plan #1 the change`
- **THEN** both hold the delivery title and neither holds the plan title

#### Scenario: A gate read that fails

- **WHEN** the compare read of a delivery pull request fails, and the pull request has auto-merge armed
- **THEN** the row turns off auto-merge and posts one comment that names the error
