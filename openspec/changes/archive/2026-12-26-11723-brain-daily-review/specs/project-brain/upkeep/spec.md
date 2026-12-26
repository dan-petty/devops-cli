## MODIFIED Requirements

### Requirement: The mode of the daily command is the setting behind confirm
`devops roadmap brain daily` SHALL use the mode of the setting `roadmap.brain.mode` when `--confirm` is given, as `devops roadmap step review` does, and SHALL use mode `plan` with no `--confirm`. A run in mode `plan` SHALL judge no shortlist, SHALL write the verdicts of the brain review to the run log only, and SHALL write only derived index data, run records and the planned proposal fields, with no `brain-entries` field and no relation label.

#### Scenario: No confirm, or a plan setting
- **WHEN** a test runs the daily command with no `--confirm`, and again with `--confirm` and `roadmap.brain.mode` at `plan`, over the same 12 shortlists and the same scripted judge
- **THEN** each run judges no shortlist, writes no `brain-judged` key, writes the planned proposal fields only, and exits 0

### Requirement: The daily run stops at the daily ceiling
One count SHALL hold the spend of each model call of the daily run, over all scopes and in each mode. The consolidate step SHALL pass the remaining ceiling of the setting `roadmap.brain.daily_cap_usd`, at most 0.10 USD, to the job, which SHALL stop before the next judge call would pass it. The step SHALL count the shortlists that it leaves, and a run that the ceiling stopped SHALL end with result `partial`.

#### Scenario: The judge cost reaches the ceiling before ten calls
- **WHEN** a test runs the daily command with 12 shortlists that have no judge result, a judge that costs 0.01 USD a call and `roadmap.brain.daily_cap_usd` at 0.05 USD
- **THEN** the judge gets at most 5 calls, the run spends at most 0.05 USD, the run record of the consolidate task holds `unjudged` at `7`, and the daily run ends with result `partial`

#### Scenario: One ceiling for all steps of the day
- **WHEN** a test runs the daily command for 2 repositories with scripted steps that each pay 0.03 USD for a model call, in mode `plan` and in mode `on`
- **THEN** the second repository gets a spend of 0.03 USD, and the brain review gets a cap of 0.10 USD with 0.06 USD spent

### Requirement: Daily task sequence and bounds
The `daily` task SHALL run `repair`, `proposals`, `consolidate`, and `evaluate` in order without calling `due_jobs`, starting in `RowMode` `plan` and enforcing the hard `0.10` USD ceiling. `repair` SHALL run in full in `plan` mode. After the steps of all scopes, the command SHALL run the task `review` once (#11723). The `proposals` step SHALL run after `repair` and before `consolidate` and `evaluate`.

#### Scenario: Daily run obeys plan mode and ceiling
- **WHEN** `daily` runs with default settings or when spend reaches `0.10` USD
- **THEN** `plan` writes only derived index data, planned proposal fields and run records, and reaching the USD ceiling stops before exceeding it with `result=partial`

#### Scenario: The recorded step order
- **WHEN** a test passes a recorder for each of the `repair`, `proposals`, `consolidate` and `evaluate` steps to `brain_upkeep.run_daily` with mode `on` in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the recorded order is `repair`, `proposals`, `consolidate`, `evaluate`

### Requirement: Consolidate rules and bounds
`consolidate` SHALL apply deterministic merges (`tool_id`, `(repo, path)`, Jaccard >= `0.5`), change at most `200` entries, judge at most `10` unjudged shortlists, read the `brain-entries` hash at run time, embed each entry that the review can pair, send the 5 nearest unlabelled pairs to the review, and write no due mark.

#### Scenario: Bounded consolidate merges cleanly
- **WHEN** `consolidate` runs over unjudged shortlists, pairs, and rule merges
- **THEN** bounds are enforced and no `brain-consolidate` key is created

### Requirement: Consolidate reads durable entries at run time
The `consolidate` step SHALL read the `brain-entries` hash at run time, embed each approved active entry that holds no `injection` and no `action` mark, select the 5 nearest pairs by cosine similarity whose entries name each other in no label, send them to the review, and record the count as `cases_recorded`. Mode `plan` SHALL also read the entries that the accept step would write and those that wait for approval. The step SHALL write no relation label.

#### Scenario: The consolidate step reads entries written by the proposals step
- **WHEN** a test seeds 10 approved unlabelled entries with links in the fake `valkey-roadmap`, calls `brain_upkeep.run_consolidate` with mode `on` and a recorder review, and asserts the review receives 5 cases in `tests/roadmap/test_roadmap_brain_daily.py`
- **THEN** the review receives 5 cases, and the consolidate step reads the entries from the `brain-entries` hash

#### Scenario: An entry that waits for approval
- **WHEN** a test runs the consolidate step in mode `on` after the proposals step wrote an entry, and again after a verdict of the curator approved it
- **THEN** the first run gives no pair, and the second run gives the pair of that entry and the approved one

#### Scenario: A label on one pair
- **WHEN** entry A holds the label of a pair with entry B
- **THEN** the pair A and B goes to no review, and A goes to the review with a third entry

#### Scenario: The embedding model does not answer
- **WHEN** the run embedder raises that the gateway does not answer
- **THEN** the step writes one warning, records no pair, and ends with its normal result

### Requirement: The brain-daily command uses all scopes
`devops roadmap brain daily` SHALL offer `--all-scopes` and SHALL not offer `--repo`; with `--all-scopes` it SHALL run the daily step for each repository of `service.repos` the proposals step for the owner scope, and then one review of the entries of all scopes. When a step of a repository fails, the command SHALL make no review, because the Workflow runs the command again. The `repair`, `consolidate` and `evaluate` subcommands SHALL keep `--repo`.

#### Scenario: The command options
- **WHEN** a test calls `devops roadmap brain daily --help` and runs the command with `--all-scopes` in `tests/commands/test_roadmap_brain.py`
- **THEN** the help lists `--all-scopes` and no `--repo`, and the command calls `brain_upkeep.run_daily` for each configured repository and the proposals step for the owner scope

#### Scenario: One review for all scopes
- **WHEN** a test runs the command for 2 repositories with scripted steps
- **THEN** the review runs once, after both repositories and the owner scope, and gets the pairs of all 3 scopes

#### Scenario: A step of a repository fails
- **WHEN** the step of the first repository ends with the exit code 75
- **THEN** the second repository and the owner scope get their steps, no review runs, and the command exits 75

### Requirement: Transactions, audit trail, and instruments
Upkeep tasks SHALL apply changes via `WATCH/MULTI/EXEC`, stop cleanly on `SIGTERM` (`result=stopped`, exit `0`), exit `75` on Valkey errors, emit IDs-only JSON logs with no `brain-events` stream and no hidden comment blocks, and update the six active `devops_cli_brain_*` upkeep instruments with no undurable gauge.

#### Scenario: Safe stop and audit telemetry
- **WHEN** a Valkey connection error or `SIGTERM` occurs during upkeep, or a change is audited
- **THEN** connection errors exit `75` with zero GitHub calls, `SIGTERM` records `result=stopped` exiting `0`, audit logs emit IDs-only JSON with zero `XADD` commands, and no `devops_cli_brain_undurable_entries` series is emitted
