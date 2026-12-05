## ADDED Requirements

### Requirement: The row turns off an armed auto-merge of a held pull request

For each open pull request of an item whose change folder holds an unfinished step before the merge, the row `watch` SHALL turn off auto-merge when the pull request has it armed, and SHALL make no merge request. It SHALL read the gate again on each round while the pull request has auto-merge armed.

#### Scenario: An armed auto-merge is turned off

- **WHEN** a round reads an open pull request of an item whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation for the node id of the pull request, posts one comment that names the step, and sends no `mergePullRequest` request

#### Scenario: A plan pull request

- **WHEN** a round reads the plan pull request of an item whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends no mutation and posts no comment

#### Scenario: A gate read that fails

- **WHEN** the compare read of the pull request fails, and the pull request has auto-merge armed
- **THEN** the row turns off auto-merge and posts one comment that names the error

### Requirement: The row keeps one comment that names each step

The row SHALL keep one comment marked `<!-- devops roadmap pre_merge -->` that names each unfinished step, SHALL edit it in place, and SHALL post no second one. It SHALL judge each head once, keeping the head it judged in the ledger field `pre_merge_head`.

#### Scenario: Two unfinished steps in one comment

- **WHEN** the change holds the two unfinished steps `Run the live move` and `Pending a person: move the volume of the database` before the merge
- **THEN** the row posts one comment whose body holds both texts, and no second comment

#### Scenario: A new head with the steps ticked

- **WHEN** the row judged a head that held an unfinished step, and the next head of the same pull request ticks it
- **THEN** the row posts no comment for the new head and sends no mutation

#### Scenario: The same head in two rounds

- **WHEN** the row judges the same head in two rounds, and auto-merge is not armed
- **THEN** the row reads the gate once and posts one comment
