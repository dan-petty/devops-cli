## ADDED Requirements

### Requirement: The job writes the title and the body of the draft
Right before it pushes, the job SHALL set the title and the body of a draft that exists, with `build_body` for the body: the why of the `proposal.md`, `Closes #N`, and `Change:` with the change folder in a code span. It SHALL NOT cut the why. A why that does not fit, or that holds a closing keyword, SHALL give way to the title of the issue. A draft of a new branch SHALL get the same title and body after its first push.

#### Scenario: The body
- **WHEN** the job finishes the change of item 7
- **THEN** the body of the pull request starts with the why of the proposal, holds `Closes #7` before the `Change:` line, and ends with the `Change:` line of the change folder

#### Scenario: A change that is not archived
- **WHEN** the run leaves the change folder active
- **THEN** the `Change:` line names `openspec/changes/<change>/`

#### Scenario: A why that closes an issue
- **WHEN** the why holds a closing keyword for an issue, or the proposal has no why
- **THEN** the body holds the title of the issue as its why

#### Scenario: A refused body stops the item
- **WHEN** `build_body` refuses the title of the issue too
- **THEN** the job stops the item with the class `refused_reply` and sends no `PATCH` of the pull request

### Requirement: A Planned item gets a new branch for its agent
For a Planned item the job SHALL make the branch `<type>/<issue>-<slug>` at `origin/<default branch>`. The type is the Conventional Commit type of the title of the item, and the slug is the one of the change folder. The job SHALL run its agent on the change, as it does for a Staged item.

#### Scenario: A Planned item
- **WHEN** a Planned item has a change on `origin/main`, and the run commits the work and archives the change
- **THEN** `origin` holds the new branch with one commit of the bot, GitHub received one draft pull request whose body starts with `Closes #<issue>`, `implement.result` is `drafted`, and the Status is In Review

### Requirement: A Planned item gets a draft at its first push
`publish` SHALL push the new branch of a Planned item with an empty lease, so the push fails when the branch exists, and SHALL open a draft pull request into the default branch at once. The first body SHALL hold the closing keyword of the delivered issue once (`Closes #<issue>`) and no other closing keyword. `publish` SHALL record the pull request. A stop SHALL push nothing and open no draft.

#### Scenario: A run with no commit
- **WHEN** the agent of a Planned item makes no commit
- **THEN** `origin` holds no branch for the item, no pull request opened, the Status is Blocked, and `implement.stopped` names the step of the agent

#### Scenario: A draft that GitHub refuses
- **WHEN** GitHub refuses the draft pull request after the push
- **THEN** `publish` removes the branch from `origin` with a lease on its push, stops the item, and the record holds no pull request

### Requirement: The agent phase rebases once before the agent
The agent phase SHALL rebase once, before the agent starts, onto the tip of the default branch that `prepare` recorded, when `prepare` chose a rebase. At a stop on generated documents or `uv.lock` only, it SHALL take the side of the default branch by the stage of the index, run `uv lock` for the lock file, and name the taken files in the task of the agent. Another stop, or a settle that fails, SHALL abort the rebase and stop the item with the class `conflict`.

#### Scenario: A main that moved
- **WHEN** `main` gains a commit before the Job starts
- **THEN** the pushed branch on `origin` holds that commit

#### Scenario: A generated document that conflicts
- **WHEN** the branch and `main` change a generated document
- **THEN** the rebase takes the document of `main`, and the task of the agent names it

#### Scenario: A conflict that no rule settles
- **WHEN** `main` changes a source file that the branch changed
- **THEN** the item stops with the class `conflict`, the comment names the conflicting path, and `origin` keeps the item branch as it was

## MODIFIED Requirements

### Requirement: One function decides when a draft pull request is ready
`draft_readiness` SHALL take a draft pull request, its kind (stage plan, implement, agent or person), its recorded item, its check runs and its change folder, and SHALL answer ready, wait or refuse with a reason. A stage plan is complete when its title summary and its body are not placeholders. An implement pull request is complete when every task of `tasks.md` is ticked and the change is archived. An agent's or a person's pull request is complete when its author says so.

#### Scenario: An incomplete implement pull request is refused
- **WHEN** the function reads a pull request of kind implement whose change has one unticked task
- **THEN** it answers refuse and the reason names the count of unticked tasks

#### Scenario: A complete plan with passing checks is ready
- **WHEN** the function reads a pull request of kind stage plan whose title summary and body are not placeholders and whose check runs all passed
- **THEN** it answers ready

#### Scenario: A stage plan with a placeholder title summary is refused
- **WHEN** the function reads a pull request of kind stage plan whose title is `docs(spec): plan #3321 x` and whose body is not a placeholder
- **THEN** it answers refuse and the reason names a placeholder summary

#### Scenario: A stage plan with a placeholder body is refused
- **WHEN** the function reads a pull request of kind stage plan whose title summary is not a placeholder and whose body is `x`
- **THEN** it answers refuse and the reason names a placeholder body

#### Scenario: An author's pull request waits for the author
- **WHEN** the function reads a pull request of kind person or agent whose author has not said that it is complete
- **THEN** it answers wait

#### Scenario: Checks decide after completeness
- **WHEN** the function reads a complete pull request with one failed check, and another with one running check
- **THEN** it answers refuse for the first and wait for the second

#### Scenario: An extra check can refuse
- **WHEN** a test gives the function an extra check that refuses
- **THEN** it answers refuse with the reason of that check, even for a complete pull request with passing checks

### Requirement: The summary of the delivery title comes from the plan
The summary of the title SHALL be `## Summary` of the proposal, else the plan summary (the text after `docs(spec): plan #<issue>` or `docs(openspec): plan #<issue>` in the subject of the commit that adds `proposal.md`, without a final `(#<pull>)`), else the first item of `## What Changes`. The job SHALL use the summary of the title of the issue when no source gives one, or when the pull request form refuses the title with it.

#### Scenario: A Planned item
- **WHEN** the commit on `main` that adds the change folder of item 1 has the subject `docs(openspec): plan #1 Keep the last comment of a thread (#4)`, and the proposal has no `## Summary`
- **THEN** the title of the pull request is `fix(roadmap): Keep the last comment of a thread`

#### Scenario: No plan title
- **WHEN** no source gives a summary, and the title of the issue is `fix(roadmap): the job drops a comment`
- **THEN** the title of the pull request is `fix(roadmap): the job drops a comment`

#### Scenario: A plan summary that the form refuses
- **WHEN** the summary of the plan has 64 characters
- **THEN** the title of the pull request is the title of the issue, and the job does not stop the item

### Requirement: The run ends at the draft pull request
After the job sets the title and the body of the draft and comments the run, it SHALL ask `draft_readiness` with no check runs, and a refusal SHALL stop the item at the step `ready`. Then it SHALL end the run: it SHALL record `implement.result` as `drafted`, the pull request, the commit and the spend, set Status to In Review, and comment the spend on the item. The job SHALL NOT watch the checks, run `gh pr ready` or merge.

#### Scenario: The end of a run
- **WHEN** the run commits the work with each task ticked and the change archived
- **THEN** the draft holds the final title and body, `gh pr ready` ran never, `implement.result` is `drafted`, and the Status is In Review

#### Scenario: A draft that the readiness function refuses
- **WHEN** the run leaves the change not archived
- **THEN** the item is Blocked at the step `ready`, and the record holds no `implement.result` equal to `drafted`

### Requirement: The option skips the rebase of the agent phase
`devops roadmap implement` SHALL accept a `--no-rebase` option. With it, `prepare` records no rebase in the inputs of the agent phase, the agent phase makes no rebase, and the base of the patch is the tip of the pushed branch, or the tip of the default branch for a new branch. The agent phase SHALL take the choice of `prepare`, so its base and its patch agree.

#### Scenario: The option skips the rebase
- **WHEN** a runner Job runs `roadmap implement --repo <owner/name> --item 7 --confirm --no-rebase` in a real repository whose `origin/main` holds a commit that the branch lacks
- **THEN** the agent phase runs no `git rebase`, and `publish` puts the work of the run on the old tip of the branch with a lease on it

## REMOVED Requirements

### Requirement: The job runs the unticked groups in order and finishes the change
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step commit title carries the type and scope of the item
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step commit title holds the issue reference once
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The comment of a run names the comments of the item that the steps read
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The pull request comment names the tools of the job
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The job commits the documentation and the archive, and pushes
**Reason**: The agent archives the change and commits its own work, and `publish` writes one commit (#8040).
**Migration**: None.

### Requirement: Commit stage runs before docs and archive commits
**Reason**: The agent archives the change and commits its own work, and `publish` writes one commit (#8040).
**Migration**: None.

### Requirement: The archive commit keeps its docs type
**Reason**: The agent archives the change and commits its own work, and `publish` writes one commit (#8040).
**Migration**: None.

### Requirement: The job skips a phase that passed at the same head
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: A prompt change waits for its live eval scores
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: A refused body is rebuilt once
**Reason**: The job asks no model to rewrite a body: the title of the issue stands in (#8040).
**Migration**: None.

### Requirement: The job rewrites the pull request after the push
**Reason**: The requirement `The job writes the title and the body of the draft` replaces it (#8040).
**Migration**: None.

### Requirement: A Planned item gets a new branch
**Reason**: The requirement `A Planned item gets a new branch for its agent` replaces it (#8040).
**Migration**: None.

### Requirement: A Planned item gets a draft pull request at its first push
**Reason**: The requirement `A Planned item gets a draft at its first push` replaces it (#8040).
**Migration**: None.

### Requirement: The agent phase rebases once and settles each stop
**Reason**: The requirement `The agent phase rebases once before the agent` replaces it (#8040).
**Migration**: None.
