## MODIFIED Requirements

### Requirement: The cleanup of a stage round comes before any create
The `stage` row of the Service SHALL clean nothing: the cleanup row removes the orphans and the staged branches of closed items, and writes the rejections. The selection of the stage row SHALL read the heads of `origin` as they are, so the App-only branch and `stage.pending` mark of a `Ready` orphan stay, and the Job of that item is created in the same round.

#### Scenario: An old orphan
- **WHEN** a Ready item holds an intent mark of 2 hours and a pushed branch with no pull request
- **THEN** the round keeps the App-only branch and `stage.pending` mark and creates the Job of the item in the same round

#### Scenario: The stage row cleans nothing
- **WHEN** the row runs with an old orphan of an item that is not Ready
- **THEN** the round calls none of the cleanup reads, and the branch stays for the cleanup row

### Requirement: An evicted stage Job is free 3 times on one body
A Job that is gone SHALL leave its item due at once with no failure mark, 3 times on one body. A later eviction on the same body SHALL record the failure class `ci_infra`.

#### Scenario: A Job that is gone
- **WHEN** the check-out names a Job that the list does not hold
- **THEN** the item holds the result `evicted`, no failure mark and an eviction count of 1, and the round creates its Job again

#### Scenario: The fourth eviction on one body
- **WHEN** the Job of the item is gone for the fourth time on one body
- **THEN** the item holds the failure class `ci_infra`, waits, and holds no count toward the split

#### Scenario: An orphan of a recovered item
- **WHEN** the cleanup row removes the orphan of an item that the stage row freed
- **THEN** the item keeps its failure marks, its count and `stage.evictions`, and a later round inside the wait leaves it out as `failed_lately`
