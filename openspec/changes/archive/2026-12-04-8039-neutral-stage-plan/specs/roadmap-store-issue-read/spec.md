## REMOVED Requirements

### Requirement: A row leaves out an item that is no issue of the repository
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: A row leaves out an item that left the repository
A row that gets `GitHubNotAnIssueError` for the number of one of its items SHALL leave that item out, SHALL record no failure for it, and SHALL go on with its other items in the same round. This holds for the alternatives round, for each pass that runs its writes through `write_each`, and for `prepare` of the stage job.

#### Scenario: An alternatives round whose first read of the item is its comments
- **WHEN** the snapshot of a lane holds the open item 7, whose type is a skip class, and the open item 9, whose type is no skip class, issue 9 is moved to `acme/other` in `GitHubFake`, and the lane runs two rounds of the alternatives check
- **THEN** the first round checks item 7 and holds no failure, the model gets no request, the fake GitHub holds no request with `POST`, `PATCH` or `DELETE` for issue 9, and the second round selects no item

#### Scenario: Ten items leave the repository at one time
- **WHEN** the snapshot of a lane holds the open items 1 to 11, five of them of a skip class, the items 1 to 10 are moved to `acme/other` in `GitHubFake`, and the lane runs one round of the alternatives check
- **THEN** the round raises no error, checks item 11, holds no failure, and the store of the next round lists item 11 only

#### Scenario: The Status passes of the row implement
- **WHEN** the snapshot of a lane holds the items 6, 7 and 8, each Blocked by a stop of the Service, and the Ready item 9 whose plan is on the default branch, issue 7 is moved to `acme/other` as issue 12 in `GitHubFake`, so its issue route answers with issue 12 and its comments route answers 404, and the lane runs `sync_statuses`, `clear_closed_issues` and `clear_stops`
- **THEN** the three results hold no failure, the sweep sets the Status of item 9, the stop pass lists the comments of the items 6, 7 and 8, the store lists the items 6, 8 and 9, and the log holds one line that names `#7`, with `acme/other#12`

#### Scenario: The item of a stage Job left after its selection
- **WHEN** `prepare_stage_job` runs for a Ready item, and the read of the comments of that item raises `GitHubNotAnIssueError` for its number
- **THEN** `prepare_stage_job` ends the run, the job record of the item holds no key that starts with `stage.failed`, and the run folder holds no inputs of the agent

#### Scenario: A write that fails for another number
- **WHEN** `write_each` runs a write of item 8 that raises `GitHubNotAnIssueError` for number 7
- **THEN** `write_each` records one failure of item 8 with the error `GitHubNotAnIssueError`
