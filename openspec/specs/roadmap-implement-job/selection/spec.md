# roadmap-implement-job/selection Specification

## Purpose
The items that an implement round takes: the filter, the order, the effort passes, the items that it leaves out, and the plan check that it runs once for each run.

## Requirements

### Requirement: The job takes a Staged or a Planned item that the filter names
A Staged item SHALL have a recorded branch on `origin` and an open draft pull request. The pair is `implement.branch` and `implement.pr`, else `stage.branch` and `stage.pr`. A Planned item SHALL have no recorded branch on `origin` and its change folder on `origin/<default branch>`. A branch on `origin` makes it Staged. The default filter SHALL be `status=ready` and `status=planned`. `--limit` SHALL default to 1.

#### Scenario: The default filter
- **WHEN** the roadmap holds a Staged Ready P1 bug of low effort, a Staged Ready P1 bug of high effort, a Staged Ready P3 feature of low effort, and a Staged Ready P2 bug of medium effort
- **THEN** the plan selects the first item when the limit is 1, and with a limit of 2 it selects the first item and the feature; it does not select the bug of high effort, and it does not select the bug of medium effort, which the fallback pass takes only when no low-effort item is selectable

#### Scenario: A plan on the default branch and a branch that is gone
- **WHEN** a Ready P1 bug of low effort has a record with a merged `stage.pr` and a `stage.branch` that is not on `origin`, and `origin/main` holds its change folder
- **THEN** the plan selects it as a Planned item, with the branch `fix/<issue>-<slug>` and no pull request, and the slug is the one of the change folder

#### Scenario: A plan on the default branch and a branch that is there
- **WHEN** the staged branch of the item is on `origin` with an open draft, and `origin/main` also holds the change folder
- **THEN** the plan selects the item with its staged branch and its pull request, as a Staged item

#### Scenario: Two Planned items
- **WHEN** two Ready P1 bugs of low effort have their change folders on `origin/main`, and the limit is 2
- **THEN** the plan selects both, the lower number first

#### Scenario: A Planned feature
- **WHEN** a Ready P2 item titled `feat(cli): add a flag`, of low effort, has its change folder on `origin/main` and no branch
- **THEN** the plan selects it as a Planned item with the branch `feat/<issue>-<slug>`

#### Scenario: An item with the Status Planned
- **WHEN** a P1 bug of low effort has the Status Planned and its change folder is on `origin/main`
- **THEN** the plan selects it as a Planned item

### Requirement: The job leaves out an item and says why

The job SHALL leave out, with a reason in the plan, an item that the filter names and that is neither Ready nor Planned, is neither Staged nor Planned, holds `implement.stopped`, fails the check of `roadmap-author-trust`, has a commit past the default branch by anyone but the App other than a clean merge, is held by a worktree, or whose pull request is not an open draft. A clean merge is a merge commit whose tree is the one that `git merge-tree --write-tree` gives for its two parents.

#### Scenario: An item that is not Staged
- **WHEN** a Ready P1 bug of low effort has no `stage.pr` in its record and no change folder on `origin/main`
- **THEN** the plan leaves it out with the reason that it is neither Staged nor Planned

#### Scenario: An item with a stop on record
- **WHEN** a Staged item holds `implement.stopped`
- **THEN** the plan leaves it out with the reason that names the stop and the comment `implement: retry`

#### Scenario: An item of a bot with no approval
- **WHEN** a Staged item of the Service App's bot has no approval of refine's review, or its body changed after the review
- **THEN** the plan leaves it out with the reason that no review approved its body as it is now

#### Scenario: A commit by another author
- **WHEN** the branch of a Staged item holds a commit whose author is not the App
- **THEN** the plan leaves the item out with the reason that names the author

#### Scenario: A clean merge by a person
- **WHEN** the branch of a Staged item holds a commit by the App and a merge commit by a person whose tree is the tree of the clean merge of its parents
- **THEN** the plan does not leave the item out for that merge commit

#### Scenario: A merge by a person that changes a file
- **WHEN** the branch of a Staged item holds a merge commit by a person whose tree differs from the tree of the clean merge of its parents, because the merge changed a file or resolved a conflict
- **THEN** the plan leaves the item out with the reason that names the author

#### Scenario: The pull request is not an open draft
- **WHEN** the pull request of a Staged item is ready for review, or closed
- **THEN** the plan leaves the item out with the reason that its pull request is not an open draft

#### Scenario: A retry comment
- **WHEN** a Staged item holds `implement.stopped` and a comment `implement: retry` by the owner, made after the stop comment
- **THEN** the plan selects the item, and the run clears `implement.stopped` before the first step

#### Scenario: A retry comment by a stranger
- **WHEN** the comment `implement: retry` comes from a user who is not the owner, a member or a collaborator
- **THEN** the item stays left out

#### Scenario: A closed Planned item
- **WHEN** `--item N` names a closed issue whose change folder is on `origin/main`
- **THEN** the plan leaves it out because it is closed

#### Scenario: The item of a Job that runs
- **WHEN** the Service set an item In Progress for the Job it made, and the Job plans the item with `--item`
- **THEN** the plan selects the item

#### Scenario: An item that is In Progress with no Job
- **WHEN** an item is In Progress and its record names no Job
- **THEN** the plan leaves it out with its Status

### Requirement: The job leaves out a Planned item that is held, archived or incomplete

The job SHALL leave out, with a reason in the plan, a Planned item that a branch or worktree holds, that is archived, that has no branch name or no `tasks.md`, or whose every task is ticked.

#### Scenario: A Planned item that another agent holds
- **WHEN** the change folder of a Ready item is on `origin/main` and `origin` holds a branch `fix/<issue>-other` for it, which is not its recorded branch
- **THEN** the plan leaves the item out with the reason of the held issue

#### Scenario: A Planned item whose change is archived
- **WHEN** `origin/main` holds only the archived folder of the item
- **THEN** the plan leaves the item out and says that its change is archived on `main`

#### Scenario: A Planned item whose change has no tasks.md
- **WHEN** the change folder of a Planned item on `origin/main` holds no `tasks.md`, and a second Planned item is valid
- **THEN** the plan leaves the first item out with a reason that names the folder and the error of git, and selects the second item

#### Scenario: A Planned item with every task ticked
- **WHEN** the `tasks.md` of the change folder on `origin/main` has no unticked task
- **THEN** the plan leaves the item out and says that every task is ticked

### Requirement: The job leaves out an item that an agent or a person claimed
The job SHALL take no Item that holds `owner/agent` or `owner/human`, `--item` included, and the plan SHALL give the reason "It is claimed by agent." or "It is claimed by human.". An Item that holds `owner/service` SHALL not be left out for its owner.

#### Scenario: A claimed Staged Item
- **WHEN** a Staged Item that the filter names holds `owner/human`
- **THEN** the plan selects no Item and lists the Item as left out with a reason that contains "claimed by human"

#### Scenario: An agent claimed the named Item
- **WHEN** `--item` names an Item that holds `owner/agent`
- **THEN** the plan lists it as left out with a reason that contains "claimed by agent"

#### Scenario: The Service holds the Item
- **WHEN** a Staged Item holds `owner/service`
- **THEN** the plan selects it

### Requirement: The plan lists the items that matched no filter when asked
`implement --plan` SHALL list, under "Matched no filter" and only with `--why`, each open item that the filter does not name. Each line SHALL name the family that the item misses, the values the filter takes, and the value the item has. The section SHALL not be part of "Left out". Without `--why`, the output SHALL not change.

#### Scenario: Why
- **WHEN** the default filter is in force and a Planned item holds `effort/high`
- **THEN** `implement --plan --why` lists the item under "Matched no filter" with the family `effort`, the values `low or medium`, and the value `high`

#### Scenario: No why
- **WHEN** the same plan runs without `--why`
- **THEN** the output has no section "Matched no filter"

### Requirement: The job takes the effort passes in order
The job SHALL run one pass for each value of the setting `roadmap.implement.effort`, in the order of the setting. Each pass SHALL take the items of its effort that the filter names, highest priority first. The first pass that takes an item SHALL supply the run, up to the limit.

#### Scenario: A low-effort item is taken before a medium-effort item
- **WHEN** the store holds a Staged Ready P0 item of medium effort and a Staged Ready P2 item of low effort, and the limit is 1
- **THEN** the plan selects the low-effort item and does not select the medium-effort item

#### Scenario: A medium-effort item is taken when no low-effort item is selectable
- **WHEN** the store holds one Staged Ready item of medium effort and no low-effort item, and the limit is 1
- **THEN** the plan selects the medium-effort item, and the plan names the effort pass `medium` as the fallback

#### Scenario: A high-effort item stays out of the default set
- **WHEN** the store holds one Staged Ready item of high effort and no low-effort or medium-effort item
- **THEN** the plan selects no item

### Requirement: A pass that takes no item lets the next pass run
A pass that takes no item SHALL let the next pass run. The items that an earlier pass left out SHALL keep their reasons.

#### Scenario: A claimed low-effort item lets the fallback pass take a medium-effort item
- **WHEN** an agent claims the only Staged Ready low-effort item, a Staged Ready item of medium effort is free, and the limit is 1
- **THEN** the plan selects the medium-effort item and leaves out the low-effort item with the reason that it is claimed

### Requirement: An explicit effort filter replaces the set
When the filter names `effort`, the job SHALL run one pass with the filter as given, and the setting SHALL not apply.

#### Scenario: An explicit effort filter replaces the set
- **WHEN** the job runs with `--filter effort=high`, and the store holds a Staged Ready item of high effort and a Staged Ready item of low effort
- **THEN** the plan selects the high-effort item only

### Requirement: The effort set is a setting
The setting `roadmap.implement.effort` SHALL hold the ordered effort values of the job, and SHALL default to `low` and then `medium`. Each value SHALL be `low`, `medium` or `high`. The setting SHALL refuse a value that is no effort value, and a value that it holds twice. The refusal SHALL name the value.

#### Scenario: One effort value in the set
- **WHEN** the setting `roadmap.implement.effort` holds `low` only, and the store holds one Staged Ready item of medium effort and no low-effort item
- **THEN** the plan selects no item

#### Scenario: The default set
- **WHEN** no config file or variable sets `roadmap.implement.effort`
- **THEN** the setting is `low` and then `medium`

#### Scenario: An unknown value
- **WHEN** `roadmap.implement.effort` holds `low` and `huge`
- **THEN** the settings load fails with a validation error that names `huge`

#### Scenario: A value held twice
- **WHEN** `roadmap.implement.effort` holds `low` and `low`
- **THEN** the settings load fails with a validation error that names `low`

### Requirement: The run report names the effort pass
The run report of the job SHALL name the effort pass that the run uses. When the pass is not the first value of the set, the report SHALL name it as the fallback pass.

#### Scenario: A run takes a medium-effort item
- **WHEN** the plan selects a medium-effort item because no low-effort item is selectable
- **THEN** the rendered plan states the effort pass `medium` and states that it is the fallback pass

#### Scenario: An explicit effort filter names its pass
- **WHEN** the job runs with `--filter effort=high` and the plan selects a high-effort item
- **THEN** the rendered plan states the effort pass `high` and states no fallback pass

#### Scenario: A round logs the pass of the item it selects
- **WHEN** the Service round creates a Job for a medium-effort item because no low-effort item is selectable
- **THEN** the round log names the effort pass `medium` and states that it is the fallback pass

### Requirement: The reads of one run give the same selection as a read for each item
The implement selection SHALL return for each item the target or the left-out reason that a run over that item alone returns.

#### Scenario: Three items in one run
- **WHEN** A run judges a Planned item whose plan passes, a Planned item whose plan holds a placeholder task, and a Staged item whose plan passes.
- **THEN** Each item gets the target or the left-out reason that a run over that item alone gives.

### Requirement: The implement round refuses an empty repository
`run_implement_round` SHALL raise `RoadmapImplementError` before any request to the cluster or to GitHub when `repo` is empty, because each counter of the round carries the label `repo`.

#### Scenario: A round with no repository
- **WHEN** a round runs with an empty `repo`
- **THEN** it raises `RoadmapImplementError` and sends no request to the cluster

### Requirement: The implement judge leaves out an open dependency
The implement judge SHALL leave out an item when a blocker that the Dependencies section of its body or of its plan proposal names (the rule of `roadmap-refine/waits`) gives an open blocker (the rule of `roadmap-dependency-cycle`), and the reason SHALL name each open blocker. The open parent tracker of the item SHALL NOT leave it out.

#### Scenario: An open dependency in the issue body
- **WHEN** the issue body names dependency `#123` and issue #123 is open
- **THEN** the judge leaves the item out with a reason that names `#123` and selects no target

#### Scenario: An open dependency in the plan proposal
- **WHEN** the plan proposal lists `#456: the prerequisite` and issue #456 is open
- **THEN** the judge leaves the item out with a reason that names `#456` and selects no target

#### Scenario: A closed dependency
- **WHEN** every dependency of the body and of the plan is closed
- **THEN** the judge selects the item

#### Scenario: The parent tracker in the issue body
- **WHEN** the issue body names the open parent tracker of the item as its one dependency
- **THEN** the judge selects the item

#### Scenario: The parent tracker in the plan proposal
- **WHEN** the plan proposal lists the open parent tracker of the item as its one dependency
- **THEN** the judge selects the item

### Requirement: The selection reads the checks of the plan pull request
The implement selection SHALL read the check runs at the head of the plan pull request of a Staged item and SHALL leave the item out when a check failed, was cancelled, is pending, or cannot be read. It SHALL select the item when every check settled as a pass or a skip.

#### Scenario: A plan check fails
- **WHEN** a check of the plan pull request has the `fail` bucket
- **THEN** the selection selects no target and the reason names the failed check

#### Scenario: A plan check is cancelled
- **WHEN** a check of the plan pull request has the `cancel` bucket
- **THEN** the selection selects no target and the reason names the cancelled check

#### Scenario: A plan check still runs
- **WHEN** a check of the plan pull request has the `pending` bucket
- **THEN** the selection selects no target and the reason names the running check

#### Scenario: The checks cannot be read
- **WHEN** the read returns an unread verdict
- **THEN** the selection selects no target and the reason holds the unread reason

#### Scenario: Every plan check passes
- **WHEN** every check of the plan pull request has the `pass` or `skipping` bucket
- **THEN** the selection selects the item with its branch and pull request number

#### Scenario: The head of the plan pull request names the checks
- **WHEN** the selection judges one Staged item whose record holds `stage.pr`
- **THEN** the reader receives the head SHA of that pull request once

### Requirement: The round takes only items whose change files are disjoint
The round SHALL take items in one round only when their change sets share no path and no parent-child pair. The change sets include `Changes:` paths, capability specs, and generated docs. The round MUST take only one of two overlapping items and leave the other for a later round.

#### Scenario: Two disjoint items
- **WHEN** two eligible items of one repository have change folders whose `Changes:` lines name no common path and no parent-child path pair, and the limit is 2
- **THEN** the round returns two Jobs for that round

#### Scenario: Two overlapping items
- **WHEN** two eligible items of one repository share one changed path and the limit is 2
- **THEN** the round returns one Job and leaves the other item for a later round

### Requirement: An item with no change set runs alone
The round MUST select an item alone when the plan of that item names no change file or when the round cannot read the change file set of that plan, and MUST select no other item with it.

#### Scenario: An empty change set
- **WHEN** the plan of an item that the round selects names no change file
- **THEN** the round creates one Job and no other Job in that round

### Requirement: A recorded draft is the draft of an item only on the branch of the item
The selection of the implement job SHALL take the pull request that the record of a Staged item names as the draft of the item only when the head branch of that pull request is the recorded branch of the item. For any other head branch it SHALL leave the item out with the reason of a pull request that is no open draft.

#### Scenario: An open draft on another branch
- **WHEN** the record of a Staged item names the branch `fix/1-the-job-drops-a-comment` and an open draft whose head branch is `feat/4107-add-the-rows`
- **THEN** the selection takes no item, and the reason of the item is `Its pull request #<n> is not an open draft.`

### Requirement: The implement filter is a setting
The setting `roadmap.implement.filter` SHALL hold the label filter of the implement job, as entries `family=value`, with the default `status=ready` and `status=planned`. A run with `--filter` SHALL use the entries of the option instead.

#### Scenario: A type that the setting names
- **WHEN** the setting adds `type=bug`, and a Staged Ready security item and a Staged Ready bug item of low effort are there
- **THEN** the plan selects the bug item, and the security item is not in the plan

#### Scenario: A bad entry
- **WHEN** the setting holds an entry of a family that the filter does not have
- **THEN** the settings load refuses it and names the entry

### Requirement: The job leaves out an item that a stage Job checked out
The job SHALL leave out an item whose record holds `stage.job`, with a reason that names that Job. The round of the Service and the runner Job SHALL judge this with one rule.

#### Scenario: A stage Job revises the plan
- **WHEN** a Staged item records the check-out of a stage Job in `stage.job`
- **THEN** the plan selects nothing and leaves the item out with the reason that the stage Job works on it

### Requirement: The job leaves out an item whose plan openspec refuses
The implement selection SHALL run `openspec validate <change> --type change --no-interactive` on an export of the OpenSpec folder of the revision of an item, and SHALL leave the item out when it fails, or when an issue that `## Dependencies` of the proposal names is open. A plan SHALL need no numbered task group and no `Reads:`, `Changes:` or `Verification:` line. A Staged item whose branch head holds only the archived change SHALL get no check.

#### Scenario: A plan that fails the validation
- **WHEN** `openspec validate` refuses the change of a Planned item
- **THEN** the job selects no target, and the reason holds the output of the validation

#### Scenario: A plan with plain tasks
- **WHEN** `tasks.md` holds checkboxes with no numbered group, and the change validates
- **THEN** the job selects the item

#### Scenario: A branch whose change is archived
- **WHEN** the branch head of a Staged item holds the archived change and no active one, and a person comments `implement: retry`
- **THEN** the job selects the item

### Requirement: A ready plan pull request names the merge wait
The implement job SHALL give the reason "Its plan pull request #<number> is ready for review and awaiting merge." when the pull request of the item is open, is not a draft, and is the stage plan pull request of the item. It SHALL keep "Its pull request #<number> is not an open draft." for a closed or merged pull request and for an implement pull request that left draft status.

#### Scenario: A plan that the watch row marked ready
- **WHEN** the item records the pull request as `stage.pr`, the pull request is open, and it is not a draft
- **THEN** the reason names the plan pull request and the merge wait

#### Scenario: A closed plan pull request
- **WHEN** the plan pull request of the item is closed or merged
- **THEN** the reason keeps "is not an open draft"

### Requirement: Example ConfigMap sets default implement effort
The example ConfigMap SHALL hold `roadmap.implement.effort` with its default value.

#### Scenario: Example ConfigMap validates default implement effort
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.yaml`
- **THEN** the validated `roadmap.implement.effort` setting is `low` and then `medium`

### Requirement: The job takes the highest priority and lowest number first
A run SHALL take the items that the filter names with the highest priority first. Among equal priorities it SHALL take the lowest issue number first. An item with no priority SHALL go last.

#### Scenario: Priority order
- **WHEN** the roadmap holds a Staged Ready P3 item and a Staged Ready P0 item, both of low effort
- **THEN** the plan selects the P0 item first

#### Scenario: Same priority goes by lowest number
- **WHEN** two items of one priority are eligible
- **THEN** the plan selects the lower issue number first

### Requirement: Selection marks plans older than item text
`_Judge.judge` SHALL set `plan_older=True` on `ImplementTarget` when `stage.text_hash` differs from `body_hashes(item.body)[0]` and `review.text` does not equal the current hash. `render_implement_plan` and `explain_item` SHALL state that the run revises the plan.

#### Scenario: Planned and Staged items with changed text after stage.text_hash
- **WHEN** `stage.text_hash` differs from `body_hashes(item.body)[0]` and `review.text` is absent or stale
- **THEN** `_Judge.judge` sets `plan_older=True` and `explain_item` names the text change; equal hashes, missing `stage.text_hash`, or matching `review.text` leave `plan_older=False`

### Requirement: The job leaves out an item whose open plan names a workflow file
When no active change of the item is on the default branch and the `tasks.md` of its change on the plan branch names a path under `.github/workflows/`, the implement job SHALL leave the item out with a reason that names the workflow file and says that the plan must merge first. The text of the plan branch SHALL give no `workflows` permission. The job SHALL read the workflow files with `workflow_paths` (requirement "Workflow files of a plan follow the Changes line").

#### Scenario: An open plan that names a workflow file
- **WHEN** an item in Ready has an open draft plan pull request, no plan on the default branch, and a `tasks.md` on the plan branch that names `.github/workflows/example.yml`
- **THEN** the job leaves it out, and the reason names `.github/workflows/example.yml` and says that the plan must merge first

#### Scenario: An open plan that names no workflow file
- **WHEN** the `tasks.md` on the plan branch names no workflow file
- **THEN** the job takes the item on the plan branch

#### Scenario: An open plan that names a workflow file only in Reads and in task text
- **WHEN** every numbered group of the `tasks.md` on the plan branch has a `Reads: ... Changes: ...` line with no workflow path in `Changes:`, and `.github/workflows/example.yml` appears in a `Reads:` part and in a task sentence
- **THEN** the job takes the item on the plan branch, and the reason names no workflow file

### Requirement: Publish reads the workflow files of the merged plan
`publish` SHALL read the workflow files from the merged `tasks.md` of the item on the default branch with `plan_workflows`, ask for the `workflows` permission when the list is not empty, and accept a patch that changes a file of the list. The list SHALL be the result of `workflow_paths`, so `publish` SHALL refuse a patch that changes a workflow file that the plan names only in a `Reads:` part.

#### Scenario: A merged plan that names a workflow file
- **WHEN** the plan on the default branch names `.github/workflows/example.yml` and the agent changes that file
- **THEN** `PublishTarget.workflow_paths` holds the file, `publish` asks for `workflows: write`, and the run ends drafted

#### Scenario: A plan that is only on its branch
- **WHEN** the default branch holds no change of the item
- **THEN** `plan_workflows` on the default branch gives `()`

#### Scenario: A patch that changes a workflow file which the plan names only in Reads
- **WHEN** every numbered group of the merged `tasks.md` names `.github/workflows/example.yml` in its `Reads:` part and no workflow file in its `Changes:` part, and the agent patch changes `.github/workflows/example.yml`
- **THEN** `publish` refuses the patch, and the reason says that `.github/workflows/example.yml` is a workflow file that the plan does not name

### Requirement: The implement job names the reason that a named issue is no item

When `--item` names an issue that is no item, the implement selection SHALL give the first reason that the issue is no item: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label.

#### Scenario: A named onboarding issue

- **WHEN** a test in `tests/roadmap/implement/test_roadmap_implement_selection.py` plans an onboarding issue by number
- **THEN** the implement verdict gives the onboarding reason, and `uv run pytest tests/roadmap/implement/test_roadmap_implement_selection.py -q` passes

#### Scenario: A named issue of a skipped author

- **WHEN** a test in the same file plans an issue by number whose author is in `roadmap.skip_authors`
- **THEN** the implement verdict gives the skipped-author reason, and `uv run pytest tests/roadmap/implement/test_roadmap_implement_selection.py -q` passes

### Requirement: The implement round gives a planned bug item an effort
The implement round SHALL give an effort to each open item with `type/bug`, no effort, a recorded plan pull request and a `stage.size` record of at least one task, when the item is Ready or Planned. It SHALL find the items in the listing of the round. It SHALL write the effort after its Status sweep, and before it waits for a Job or plans. Each other item with no effort SHALL keep none.

#### Scenario: An alert item from refine to its Job
- **WHEN** an item holds `type/bug` and a priority and no effort, refine sets it Ready, and the stage job pushes its plan of 2 tasks
- **THEN** the next round writes `effort/low` and creates one implement Job for the item, before and after a person merges the plan

#### Scenario: A round that waits for a Job
- **WHEN** an implement Job of the repository runs, and a Planned bug item has no effort and a plan of 7 tasks
- **THEN** the round creates no Job and writes `effort/medium`

#### Scenario: An item with no measured plan
- **WHEN** an item with no effort has no `stage.size` record, has a record of no task, is no bug, is Blocked, or has no recorded plan pull request
- **THEN** the round writes no effort

#### Scenario: A plan by hand after a rejected plan
- **WHEN** a person rejects the plan of the Service, and then merges a plan by hand, so the Planned item keeps `stage.size` and holds no recorded plan pull request
- **THEN** the round writes no effort

### Requirement: The number of tasks of a plan gives its effort
At most 5 tasks in `stage.size` SHALL give the effort `Low`, 6 to 20 tasks SHALL give `Medium`, and more than 20 tasks SHALL give `High`.

#### Scenario: Items that are planned already
- **WHEN** a round starts with five Planned bug items with no effort whose plans have 1, 5, 6, 20 and 21 tasks
- **THEN** the round gives them `Low`, `Low`, `Medium`, `Medium` and `High`, and the next round writes no effort

#### Scenario: A plan with more than 20 tasks
- **WHEN** a Staged bug item has no effort and a plan of 25 tasks
- **THEN** the round writes `effort/high` and creates no Job for the item

### Requirement: The effort write keeps the effort of a person
The implement round SHALL write no effort to an item that holds one. It SHALL read the issue again before the write, and leave an item that holds an effort now or that closed. A write that fails SHALL NOT stop the other items, and it SHALL fail the row at its end. A rate limit SHALL stop the pass. `devops roadmap implement --plan`, `--why` and `--item`, and `devops roadmap explain` SHALL write no effort.

#### Scenario: An item with an effort
- **WHEN** a Planned bug item holds `effort/high` and has a plan of 2 tasks
- **THEN** the item keeps `effort/high`, and the round sends no effort write

#### Scenario: A person changes an item after the listing
- **WHEN** a person sets `effort/high` on one item and closes a second item after the round read its listing
- **THEN** the round writes no effort to these two items, writes the effort of a third item, and does not fail

#### Scenario: One write fails
- **WHEN** the effort write of one item fails with an HTTP error
- **THEN** the round writes the effort of the other item and creates its Job, and the row fails with the number of the first item

#### Scenario: A rate limit
- **WHEN** the first effort write gets a rate limit
- **THEN** the round raises the rate limit error and writes no other effort

#### Scenario: The plan of the command
- **WHEN** `plan_implement` runs with `why`, and again with `item_number`, for a Staged bug item with no effort
- **THEN** the store gets no write

### Requirement: Workflow files of a plan follow the Changes line
`workflow_paths` (`src/devops_cli/roadmap/phases/publish.py`) SHALL give the workflow files of a plan as the paths under `.github/workflows/` that the `Changes:` part of the `Reads: ... Changes: ...` line of each numbered group of its `tasks.md` names, with and without the `(new)` mark, sorted and each once. A `Reads:` part, a task sentence and a verification line SHALL name no workflow file.

#### Scenario: A plan that names a workflow file only in Reads and in task text
- **WHEN** `workflow_paths` reads a `tasks.md` whose every numbered group has a `Reads: ... Changes: ...` line with no workflow path in `Changes:`, and `.github/workflows/ci.yml` appears in a `Reads:` part, in a task sentence and in a verification line
- **THEN** `workflow_paths` gives `()`

#### Scenario: A group whose Changes part names workflow files
- **WHEN** `workflow_paths` reads a `tasks.md` with a group whose `Changes:` part names `.github/workflows/b.yml` plain and `.github/workflows/a.yml` with the `(new)` mark, and whose `Reads:` part names `.github/workflows/r.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/a.yml', '.github/workflows/b.yml')`

### Requirement: A group with no Changes line keeps its code spans
`workflow_paths` SHALL give the workflow paths of each code span of a numbered group that has no `Reads: ... Changes: ...` line, and of the whole `tasks.md` of a plan that has no numbered group, as it does today. A code block SHALL name no file. The hold of the implement job, the watch row and the right of `publish` SHALL read this one function.

#### Scenario: A group with no Reads and Changes line
- **WHEN** `workflow_paths` reads a `tasks.md` with a numbered group that has no `Reads: ... Changes: ...` line and a code span that is `.github/workflows/legacy.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/legacy.yml',)`

#### Scenario: A plan with no numbered group and a code block
- **WHEN** `workflow_paths` reads a `tasks.md` with no numbered group, one code span that is `.github/workflows/ci.yml`, and a code block that holds `.github/workflows/other.yml`
- **THEN** `workflow_paths` gives `('.github/workflows/ci.yml',)`
