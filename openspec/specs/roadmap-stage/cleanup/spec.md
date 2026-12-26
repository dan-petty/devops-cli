# roadmap-stage/cleanup Specification

## Purpose

The cleanup step and the `cleanup` row of `NO_MODEL_ROWS`. They delete the orphan, rejected and App-only branches of the roadmap and judge the closed plan pull requests, with no model call. The stage row of the Service plans only.

## Requirements

### Requirement: Cleanup step module
The change SHALL add the cleanup as one roadmap step module `src/devops_cli/roadmap/steps/cleanup.py` with the command `devops roadmap step cleanup`. The command SHALL write one JSON result line and exit 0, 1 or 75. Without `--confirm` it SHALL read and plan, and write nothing.

#### Scenario: Dry run sends no request
- **WHEN** a caller runs `devops roadmap step cleanup --dry-run`
- **THEN** the step writes one JSON result line with the status `dry_run`, the GitHub fake records 0 requests and the process exits 0

#### Scenario: Plan without confirm
- **WHEN** a caller runs the step without `--confirm` on a repository with an old orphan
- **THEN** the result line plans the delete and the branch stays on `origin`

### Requirement: No-model due table cleanup row
`NO_MODEL_ROWS` SHALL hold the row `cleanup` after the row `stage`. The row SHALL be due every `DEFAULT_ROADMAP_CLEANUP_INTERVAL_MINUTES` minutes and on a first run, and it SHALL need a clone.

#### Scenario: The row list holds cleanup
- **WHEN** the tuple `NO_MODEL_ROWS` is imported
- **THEN** the tuple holds the row `cleanup` between `stage` and `open`

### Requirement: Orphan branch age rule
The cleanup step MUST delete an orphan branch only when its `stage.pending` mark is at least `CONST_ROADMAP_STAGE_ORPHAN_AGE_SECONDS` old, its item has no pull request and no stage Job holds the item.

#### Scenario: A young orphan branch stays
- **WHEN** an orphan branch has a `stage.pending` mark 1800 s old
- **THEN** the step deletes no branch and its result line names the branch as `too_young`

#### Scenario: An old orphan branch goes
- **WHEN** an orphan branch of an item that is not Ready has a `stage.pending` mark 3700 s old, no pull request and no live unit
- **THEN** the step deletes the branch and its result line names the delete

#### Scenario: A live unit holds the item
- **WHEN** the item of an old orphan branch holds the check-out of a stage Job
- **THEN** the step keeps the branch and its result line names it as `live`

### Requirement: Lease on the judged tip
The cleanup step MUST delete a branch with `git push --force-with-lease=refs/heads/<branch>:<sha> origin :refs/heads/<branch>` against the commit that it judged.

#### Scenario: A moved tip refuses the delete
- **WHEN** a person pushes a commit to the branch after the step judged it and before the delete
- **THEN** the lease refuses the push, the branch stays and the result line reports the delete as `refused`

### Requirement: App-only branch rules
The cleanup step MUST delete a branch of the form `type/number-slug` that only the identity of the clone wrote to and that no open pull request names as its head, when its item is closed, or when its item is open, not Ready, and the branch holds no commit past the default branch.

#### Scenario: The branch of a closed item goes
- **WHEN** a closed item has an App-only branch and a second closed item has a branch with a commit of a person
- **THEN** the step deletes the first branch and keeps the second

#### Scenario: An empty branch of an item that is not Ready goes
- **WHEN** an item that is not Ready and a Ready item each have an empty branch
- **THEN** the step deletes the branch of the item that is not Ready only

### Requirement: Closed plan pull request judged one time
The cleanup step MUST judge a closed plan pull request one time. For an open New or Ready item it SHALL write the rejection record of the item, so that a later tick reads no pull request of that plan. For an open item that is neither New nor Ready it SHALL delete the recorded plan branch by the closed plan branch rule.

#### Scenario: A second tick judges nothing again
- **WHEN** the step runs again on a repository whose closed plan pull request it judged before
- **THEN** the step sends no second request for that pull request and its result line holds no decision for it

### Requirement: Two-branch gauge
The cleanup step SHALL send the gauge `devops_cli_roadmap_issue_branches` with the labels `repo` and `issue` for each issue that has a branch of the form `type/number-slug` on `origin`, and 0 once for an issue that has none after a round that counted it.

#### Scenario: The gauge counts issue branches
- **WHEN** two branches of one issue are on `origin`, and a later round finds none
- **THEN** the first round sends 2 for the issue and the later round sends 0 once

### Requirement: Stage row plans only
The `stage` row of the Service MUST NOT judge a closed item, an orphan or a rejected plan.

#### Scenario: The stage row runs no cleanup read
- **WHEN** a round of the `stage` row runs with an old orphan of an item that is not Ready
- **THEN** none of the three cleanup reads runs, the plan holds no removal and the branch stays

### Requirement: Skip vanished remote branches in cleanup
`_app_only` SHALL skip a candidate branch whose `foreign_commits` fetch fails when `git ls-remote --exit-code --heads origin refs/heads/<branch>` exits `2`, and SHALL fail the round when `origin` still holds the ref or `ls-remote` fails.

#### Scenario: Branch leaves origin mid-round
- **WHEN** a candidate branch is deleted from `origin` after `read_cleanup_round` and before `foreign_commits`
- **THEN** `run_cleanup` finishes `done`, logs the `cleanup_round` record, and writes no decision line for that branch

#### Scenario: Fetch fails while origin still holds the branch
- **WHEN** `branch_authors` fails for a branch that `git ls-remote --exit-code --heads origin refs/heads/<branch>` shows on `origin`
- **THEN** `run_cleanup` raises `GitOperationError` and logs no `cleanup_round` record

### Requirement: Closed plan branch of a started item
The cleanup step SHALL delete the recorded plan branch of an open item whose Status is neither New nor Ready when the branch is not the recorded delivery branch, the recorded plan pull request is closed with no merge, its head is the tip of the branch, only the identity of the clone wrote to the branch, and no open pull request has it as head. It SHALL change no Status, post no comment, write no `stage.rejected` record and keep the record of the plan. It MUST NOT take a New or Ready item.

#### Scenario: An In Progress item with an App-only closed plan branch
- **WHEN** the step reads an open In Progress item whose record names a plan branch and its plan pull request, the pull request is closed with no merge and its head is the tip of the branch, only the identity of the clone wrote to the branch, and no open pull request has the branch as its head
- **THEN** the step deletes the branch from `origin`, the Status of the item stays In Progress, the step posts no comment and the record of the item holds no `stage.rejected`

#### Scenario: A closed plan branch that holds the delivery
- **WHEN** the record of an In Progress item names one branch as its plan branch and as its delivery branch, and the pull request of that branch is closed with no merge
- **THEN** the branch stays on `origin` and the step sends no request for the pull request

#### Scenario: A started item that goes back to Ready
- **WHEN** the step deleted the closed plan branch of an In Progress item, the item goes back to Ready, and the step runs again
- **THEN** the rejected plan rule returns the item to New, posts its comment and writes `stage.rejected`

#### Scenario: An error that stops the run
- **WHEN** the read of the plan pull request of a started item fails with a rate limit, rejected credentials, the stop of the Service or an outage of the shared state
- **THEN** the step stops with that error and records no failure on the item

#### Scenario: A New or Ready item with a closed plan branch
- **WHEN** the step reads an open New or Ready item with a recorded plan branch, a closed plan pull request and a branch that only the identity of the clone wrote to
- **THEN** the closed plan branch rule takes no action, and the rejected plan rule returns the item to New, posts its comment and writes `stage.rejected`

### Requirement: Closed plan branch that stays
The cleanup step SHALL keep the recorded plan branch on `origin` when a commit past the default branch has an author other than the identity of the clone, when an open pull request has the branch as its head, or when the tip of the branch is not the head commit of the closed plan pull request.

#### Scenario: A commit of a person on the plan branch
- **WHEN** a commit past the default branch of the plan branch has an author other than the identity of the clone
- **THEN** the step keeps the branch on `origin` and sends no request for the pull request

#### Scenario: An open pull request on the plan branch
- **WHEN** an open pull request has the plan branch as its head
- **THEN** the step keeps the branch on `origin`

#### Scenario: A tip that is not the head of the closed pull request
- **WHEN** the tip of the plan branch is not the head commit of the closed plan pull request
- **THEN** the step keeps the branch on `origin`, records the tip in `stage.kept_tip`, and a later round sends no request for the pull request while the branch ends at that tip

### Requirement: Closed plan branch lease
The cleanup step SHALL delete the recorded plan branch with the lease on the head commit of the closed plan pull request.

#### Scenario: A commit lands on the branch before the delete
- **WHEN** a commit lands on the plan branch after the step read its tip and before the delete
- **THEN** the lease stops the delete, the branch stays on `origin` and the result line reports the delete as `refused`

### Requirement: Plan pull request read only while the branch is on origin
The cleanup step SHALL read the status of a recorded plan pull request of an open item that is neither New nor Ready only when the recorded plan branch is on `origin` and only the identity of the clone wrote to it.

#### Scenario: A recorded plan branch that is gone
- **WHEN** the record of an open In Progress item names a plan branch and a plan pull request, and `origin` holds no branch of that name
- **THEN** the step sends no request for the pull request, sends no delete request for the branch and writes no decision line for it

#### Scenario: A second round after the delete sends no request
- **WHEN** the step runs a second time after it deleted the plan branch of a started item
- **THEN** the step sends no request for the plan pull request and no delete request for the branch

### Requirement: Stage document names the Status of each branch rule
`docs/roadmap/stage.md` SHALL name the item Status that each branch-deletion rule of the cleanup row takes.

#### Scenario: The table names the Status of each rule
- **WHEN** a test reads the table of branch-deletion rules in `docs/roadmap/stage.md`
- **THEN** the row of the rejected plan rule names New and Ready, the row of the closed item rule names closed items, the row of the App-only rule names open items that are not Ready, and the row of the closed plan branch of a started item names open items that are not New and not Ready
