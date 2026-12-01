## ADDED Requirements

### Requirement: The stop comment names the class and the action left
The stop comment of the job SHALL name the failure class, the action taken and the action left, before the reason. The job SHALL record the class in `implement.failure` with `implement.stopped`, and SHALL write one line with the class and the action left to its log. A retry of a person and a clear rule of the Service SHALL remove `implement.failure` with `implement.stopped`.

#### Scenario: Repair rounds that did not pass a hook
- **WHEN** a hook still fails after 3 repair rounds and its output names `ruff`
- **THEN** the comment holds the class `lint`, the action taken `repair` with 3 rounds, and the action left `wait`

#### Scenario: A retry
- **WHEN** a trusted person comments `implement: retry` on a stopped item and the job takes it
- **THEN** `implement.failure` is removed with `implement.stopped`

### Requirement: A stop site passes the class of its cause
Each stop of the job whose cause has a class SHALL pass that class, and the stop comment and `implement.failure` SHALL hold it. The classifier SHALL NOT decide a class that a site passes. The words of the last message of the agent and the words of the task SHALL NOT change a class. A run with no commit SHALL pass `no_change_in_fix`, and a run that reaches a usage limit SHALL pass `limit_reached`.

#### Scenario: A run with no commit
- **WHEN** the agent ends with no commit and its last message says that the item is already implemented
- **THEN** the comment holds the class `no_change_in_fix` and `implement.failure` is `no_change_in_fix`

#### Scenario: A usage limit
- **WHEN** the run reaches `roadmap.implement.max_requests`
- **THEN** the class is `limit_reached` and the action left is `raise_limit`

### Requirement: A refused command stops as a refused tool
A `SecurityError` that ends an implement run SHALL give the stop the class `refused_tool`, not `ci_infra`. The action left SHALL be `wait`. The rule `digest` SHALL NOT clear the stop.

#### Scenario: A refused command
- **WHEN** a command of the run raises `SecurityError`
- **THEN** `implement.failure` is `refused_tool`, and the stop comment names the action left `wait` and the message

### Requirement: A conflict stop of the rebase names the files
When the rebase of the agent phase stops the item on a conflict, the job SHALL read the unmerged files with `git diff --name-only --diff-filter=U` before it aborts the rebase. The action left SHALL be `wait`, until #6640. The stop comment SHALL name each file, masked, at most `CONST_ROADMAP_IMPLEMENT_REASON_PATHS` paths.

#### Scenario: A conflict at the start of a run
- **WHEN** the staged branch conflicts with the default branch in a real git repository
- **THEN** the item stops with the class `conflict` and the action left `wait`, and the comment names each conflicted file

#### Scenario: A settle that fails
- **WHEN** a git command of the settle of a generated document fails
- **THEN** the agent phase aborts the rebase, the item stops with the class `conflict`, and `publish` pushes no tree of a half-done rebase

#### Scenario: A list above the limit
- **WHEN** the conflict holds more files than `CONST_ROADMAP_IMPLEMENT_REASON_PATHS`
- **THEN** the comment names the files up to the limit

#### Scenario: A secret in a path
- **WHEN** a conflicted file path holds a token that `mask_secrets` knows
- **THEN** the comment holds the masked path and not the token

## MODIFIED Requirements

### Requirement: A stopped item is Blocked and the job does not retry it
When the rebase, the run of the agent, the push or the readiness of the draft stops the item, the job SHALL post a comment that starts with the marker and names the step, the reason and the last message of the agent, SHALL set Status to Blocked, and SHALL record `implement.stopped` with the step. A stop in the agent phase SHALL push nothing. The job SHALL NOT run the item again until a clear rule removes the record. The job SHALL go on to the next selected item.

#### Scenario: A step stops
- **WHEN** the agent ends with no commit
- **THEN** the Status is Blocked, the comment holds the reason and the last message of the agent, and `origin` keeps the branch as it was

#### Scenario: A conflict on the rebase before a push
- **WHEN** the default branch holds a change that conflicts with a commit of the branch, and no rule settles it
- **THEN** the agent phase aborts the rebase, `publish` pushes nothing, the Status is Blocked, and `implement.stopped` is `rebase`

### Requirement: One shared definition lookup reports a definition at a commit
The stage job and the refine context SHALL use `definition_lines` of `src/devops_cli/roadmap/premise.py`. A Python file defines a name with a `def`, a `class` or an assignment line. If no Python file defines it, a file of another language defines it when its tree-sitter grammar finds a symbol of that name. A Markdown file defines nothing. A lookup that reads only some files that name it and finds no definition SHALL be undecided. `defines` reports a list that is not empty.

#### Scenario: Both jobs get the definition lines from one function
- **WHEN** The stage job probes a cited identifier and the refine context reads the same one at the same commit
- **THEN** Both jobs get the same definition lines from `definition_lines` of `src/devops_cli/roadmap/premise.py`.

#### Scenario: The check writes nothing
- **WHEN** The stage job probes an identifier
- **THEN** The check runs only read-only git commands and the worktree holds no change.

#### Scenario: A Rust function
- **WHEN** the commit holds `src/scout.rs` with `fn scout_reaches_target() {` on line 4, and `src/main.rs`, which calls the function
- **THEN** `definition_lines` gives only line 4 of `src/scout.rs`

#### Scenario: A shell function
- **WHEN** the commit holds `scripts/deploy.sh` with `setup_node() {` on line 2
- **THEN** `definition_lines` gives line 2 of `scripts/deploy.sh`

#### Scenario: A call and a heading are no definition
- **WHEN** only a Rust call and a Markdown heading name `scout_reaches_target`
- **THEN** `definition_lines` gives no line

#### Scenario: A Python definition costs one command
- **WHEN** a Python file and a Rust file define the name
- **THEN** `definition_lines` gives the Python line and runs one git command

#### Scenario: A cut read that finds no definition is undecided
- **WHEN** 21 Rust files call `shared_helper`, and only `src/z_util.rs`, which is after them in path order, defines it
- **THEN** `definition_lines` gives None, not an empty list

### Requirement: The job writes how its run ended
`publish` SHALL write `implement.result` as the last mark of the write that ends each run of an item: `drafted` at the draft pull request, `stopped` for a stop, `yielded` for a claim, and `skipped` for a left-out item. `prepare` SHALL clear the key. A later `publish` of the same run SHALL write nothing and give the result.

#### Scenario: A run that a claim ended
- **WHEN** a person claims the item while the agent runs
- **THEN** the record holds `implement.result` equal to `yielded`

#### Scenario: A run that stops
- **WHEN** the agent ends with no commit
- **THEN** the record holds `implement.result` equal to `stopped`, written after `implement.stopped`

#### Scenario: A second publish of a stopped run
- **WHEN** `publish` of a run stopped the item, and `publish` runs again on the same run folder
- **THEN** the second `publish` gives `stopped`, pushes nothing and posts no comment

#### Scenario: A stale result
- **WHEN** a new Job starts on an item whose record holds `implement.result` equal to `drafted`, and the Job is killed in its agent phase
- **THEN** the record holds no `implement.result`

#### Scenario: A Job of the Service that left its item out
- **WHEN** `prepare` left the item out, and the record names a Job that no round reported and holds no `implement.result`
- **THEN** `publish` records `implement.result` equal to `skipped` and posts no comment

#### Scenario: A left-out run that the record does not name
- **WHEN** `prepare` left the item out, and the record names no unreported Job or holds a result
- **THEN** `publish` changes nothing in the record

### Requirement: The stop report is on the issue once
On a stop, the job SHALL post the stop comment on the issue before it writes the comment of the run on the pull request. The stop comment SHALL be the one copy of the stop report: the failed check with the end of its output, the failure class, the reason, the last message of the agent and the retry instructions.

#### Scenario: A stop after a push
- **WHEN** the agent of a Staged item with a draft ends with no commit
- **THEN** the stop comment on the issue holds the class and the reason, and the comment of the run on the pull request holds neither

### Requirement: The comment of a stopped run links the stop comment
When the pull request exists, the comment of a stopped run SHALL hold the line "Stopped at <step>. The stop report is on #<issue>: <url>." with the page of the stop comment, and the lines that only it holds: the warnings and the counts of the run.

#### Scenario: A stop after a push
- **WHEN** the agent of a Staged item with a draft ends with no commit
- **THEN** the comment of the run on the pull request holds the line with the page of the stop comment

#### Scenario: A run that finishes
- **WHEN** a run ends at the draft
- **THEN** the comment of the run on the pull request holds no stop line

## REMOVED Requirements

### Requirement: The stop comment of a step holds the diff of the discarded work
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The stop comment shows a table of the steps
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The table cuts its rows and its cells
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The first step of a run gets the stop of the earlier Job
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A request of a stopped step is judged before the item stops
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A stop after an amendment names the action taken
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: The comment on the pull request lists each amendment with its evidence
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A group over the limit of the step is split once for each item
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: The dry run lists the writes of an amendment, a return and a split
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A false premise returns the item to New after the withdraw
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A return withdraws the pushes of earlier Jobs first
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A behavior group whose Adds line the branch tip defines returns the item
**Reason**: The Job changes no plan: no amendment, split or premise request is left (#8040).
**Migration**: None.

### Requirement: A spec that the archive validation refuses is a plan defect
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: The job proves an undeclared documents check on the base before the first step
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: A check that fails on the base stops the item before a model request
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: The stop comment names the failure class
**Reason**: The requirement `The stop comment names the class and the action left` replaces it (#8040).
**Migration**: None.

### Requirement: A stop site passes a typed class of its cause
**Reason**: The requirement `A stop site passes the class of its cause` replaces it (#8040).
**Migration**: None.

### Requirement: A command that the process runner refuses stops as a refused tool
**Reason**: The requirement `A refused command stops as a refused tool` replaces it (#8040).
**Migration**: None.

### Requirement: A conflict stop of the rebase names the conflicted files
**Reason**: The requirement `A conflict stop of the rebase names the files` replaces it (#8040).
**Migration**: None.
