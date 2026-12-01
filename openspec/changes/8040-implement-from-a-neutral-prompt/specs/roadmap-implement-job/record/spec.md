## ADDED Requirements

### Requirement: The job record of a run
The job SHALL keep `implement.sha` (the commit it ended on), `implement.branch`, `implement.pr`, `implement.plan_summary`, `implement.checked_sha`, `implement.published_sha`, `implement.stopped`, `implement.result`, `implement.spend`, `implement.tools` and `implement.repair_rounds` in the job record of the item. The spend SHALL be the sum of the model requests and tokens of every Job of the item that reached `publish`. `publish` SHALL write the record when the run ends (#3702).

#### Scenario: Spend
- **WHEN** an earlier Job spent 3 requests and the run of this Job spends 4
- **THEN** the record of the spend holds 7 requests

#### Scenario: The branch
- **WHEN** the job takes a Staged item and a Planned item to a draft pull request
- **THEN** the record of each holds its branch and its pull request

#### Scenario: A record of an older version
- **WHEN** the spend of a record holds keys that this version does not read
- **THEN** the record loads and the spend adds

### Requirement: A run has one comment on the pull request
The job SHALL read the comments of the pull request once and post one comment for its run, with the warnings about the repository, the count of tool calls and errors and the repair rounds. A stopped run SHALL add the line that links the stop comment. It SHALL write no comment when it has nothing to show.

#### Scenario: A repository with no Makefile
- **WHEN** a run ends at the draft in a repository with no `Makefile`
- **THEN** the pull request holds one comment with the marker of the run that names the `Makefile`

### Requirement: A retry clears the counted spend
The job SHALL clear `implement.spend_counted` with `implement.spend` at the start of a retry.

#### Scenario: A retry starts the count from zero
- **WHEN** a person retries an item whose record holds `implement.spend_counted`, and the new Job starts
- **THEN** the record holds no `implement.spend_counted`

## MODIFIED Requirements

### Requirement: Prepare clears the marks of the run before
`prepare` SHALL clear the marks of the run before: `implement.result`, `implement.published_sha` and `implement.repair_rounds`. It SHALL write `implement.pr` with the pull request of the target, or clear it for a new branch.

#### Scenario: The repair rounds of the Job before
- **WHEN** the record holds 3 repair rounds of the Job before, and a new Job starts
- **THEN** `prepare` clears `implement.repair_rounds`

#### Scenario: A draft that a person closed
- **WHEN** the first Job opened draft 5 and stopped, a person deleted the branch, and the next Job runs
- **THEN** the next Job opens a new draft for its branch and writes nothing to draft 5

### Requirement: Repair rounds counter
The roadmap Service SHALL increment `devops_cli_service_implement_repair_rounds_total` with the labels `repo` and `item_class` by the repair-round count of each reported Job.

#### Scenario: Repair rounds add to the counter
- **WHEN** a reported Job records two repair rounds for repository `owner/repo` and item class `feat`
- **THEN** the series `devops_cli_service_implement_repair_rounds_total{repo="owner/repo",item_class="feat"}` increases by two

## REMOVED Requirements

### Requirement: The job keeps the trace of its run
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: The spend itemizes token cost per tier
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The record keeps the size of the first request of each step
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The record keeps the tokens of each step
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: Repair rounds in the job record
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The spend of an earlier Job counts toward the item budget
**Reason**: The usage limits of the run replace the token budgets, the time limits and the extension (#8040).
**Migration**: None.

### Requirement: The end comment, the stop comment and the record show the extension of a step budget
**Reason**: The usage limits of the run replace the token budgets, the time limits and the extension (#8040).
**Migration**: None.

### Requirement: The comment and the phase marks cost five requests
**Reason**: The job writes no phase mark that a later phase reads (#8040).
**Migration**: None.

### Requirement: The job record keeps the base until the run ends
**Reason**: No run withdraws a push of an earlier Job (#8040).
**Migration**: None.

### Requirement: The job record
**Reason**: The requirement `The job record of a run` replaces it (#8040).
**Migration**: None.

### Requirement: The job keeps one comment for each run
**Reason**: The requirement `A run has one comment on the pull request` replaces it (#8040).
**Migration**: None.

### Requirement: A retry and a return to New clear the counted spend
**Reason**: The requirement `A retry clears the counted spend` replaces it (#8040).
**Migration**: None.
