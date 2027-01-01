# roadmap-phases Specification

## Purpose
A roadmap step that runs an agent splits its run into three phases, so the agent never runs next to the App key (#2695, #3702): `prepare` and `publish` hold the App key and run no agent code, and the agent phase holds the model key only. This capability holds the run folder, the patch of the agent phase and the publish of the patch, which fix-checks uses now and stage uses later (#6528).

## Requirements

### Requirement: Publish reads an output of the agent phase as data
`publish` SHALL read the state file and each output of the agent phase only when the root of the run and the folder of the file are plain folders, the file opens with `O_NOFOLLOW | O_NONBLOCK`, `fstat` shows a regular file and the size is within the limit. Each other case SHALL raise `PhaseOutputError`. An outcome or a summary with a key outside its model SHALL raise it too.

#### Scenario: A link to the environment
- **WHEN** `out/outcome.json` is a link to `/proc/self/environ`
- **THEN** the read raises `PhaseOutputError`

#### Scenario: A FIFO, a large file or a linked folder
- **WHEN** the output is a FIFO, holds more bytes than the limit, or `out/` is a link to another folder
- **THEN** the read raises `PhaseOutputError`

#### Scenario: A key outside the model
- **WHEN** `outcome.json` holds a key that the model does not name
- **THEN** the read raises `PhaseOutputError`

### Requirement: Prepare clones the issue branch plainly
`prepare` SHALL make a full clone of the repository on GitHub in the work folder of the run, which is new to the run, before any code of the pull request runs, and switch to the issue branch: the pushed branch, after the check that the App wrote each commit past the default branch, or a new branch at the tip of the default branch. It SHALL record the tip of the default branch and the lease: the tip of the pushed branch, or empty for a new branch.

#### Scenario: A pushed branch
- **WHEN** `origin` holds the branch of the item with a commit of the App
- **THEN** the clone is on that branch, and the lease is its tip

#### Scenario: A new branch
- **WHEN** `origin` holds no branch of the item
- **THEN** the clone is on a new branch at the tip of the default branch, and the lease is empty

#### Scenario: A commit of a person
- **WHEN** the pushed branch holds a commit of a person
- **THEN** `prepare` refuses the branch and names the author

### Requirement: The patch of the agent phase has a fixed format
The agent phase SHALL write each patch with `git diff --binary --full-index --no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/`, from the base to a commit, or after `git add -A` from the base to every file of the checkout. It SHALL check the exit status of git. No diff setting of the clone or of the home folder SHALL change the patch.

#### Scenario: A commit, a new file and diff settings
- **WHEN** a fixer committed a file, another file is new, and the clone sets `diff.external`, `diff.noprefix` and `color.ui=always`
- **THEN** the patch holds both files, has no color, and applies in a new clone

#### Scenario: A patch up to a commit
- **WHEN** the patch ends at a commit and the checkout holds a later file
- **THEN** the patch holds no later file

### Requirement: Tracker items ignore refine and owner person causes
`has_person_cause` SHALL return false for refine wait keys and open owner questions when `Item.is_tracker` is true.

#### Scenario: Tracker with refine or owner wait keys has no person cause
- **WHEN** a tracker item (`type/epic` or `sub_issues > 0`) holds `refine.next_step` in `("person", "split", "failed")`, matching `refine.returned_body_hash`, `refine.alternatives_asked`, `refine.blocked_by`, or unanswered `owner_question.hash`
- **THEN** `has_person_cause(item)` returns false

#### Scenario: Non-tracker item preserves person cause detection
- **WHEN** a New non-tracker item holds the same refine or owner wait keys
- **THEN** `has_person_cause(item)` returns true

### Requirement: Publish applies one patch as one commit of the bot
`publish_patch` SHALL fetch the base at depth 1 into a new repository. It SHALL run `git apply --index`, refuse a new or changed link or gitlink, a change of `.gitmodules`, a path of `.brain/` and a workflow file that the plan does not name, and commit as the bot. It SHALL give the new tree to the claim check, push nothing when the lease holds that tree, and else push `HEAD` with `--force-with-lease` on the old tip.

#### Scenario: One commit of the bot
- **WHEN** `publish_patch` gets a patch that changes a file
- **THEN** the branch on `origin` has one new commit on the base, with the bot as author and committer

#### Scenario: An author line in the patch
- **WHEN** the patch starts with a `From:` line of another person
- **THEN** the author of the commit is the bot

#### Scenario: A hostile patch
- **WHEN** the patch adds a link, a gitlink, `.gitmodules`, a path in `.git`, a path of `.brain/` or a workflow file that the plan does not name
- **THEN** `publish_patch` raises `PublishRefusedError` and pushes nothing

#### Scenario: A changed link
- **WHEN** the patch points a link of the base at another file, makes a file of the base a link, or makes a link of the base a file
- **THEN** `publish_patch` raises `PublishRefusedError` and pushes nothing

#### Scenario: A workflow file that the plan names
- **WHEN** the patch changes a workflow file that the merged `tasks.md` names by the rule of "Workflow files of a plan follow the Changes line"
- **THEN** the commit holds the change

#### Scenario: A branch that moved
- **WHEN** another writer moved the branch after the lease was read
- **THEN** `publish_patch` raises `GitOperationError`, and the commit of the other writer stays

#### Scenario: A claim before the push
- **WHEN** the claim check raises
- **THEN** nothing is pushed

#### Scenario: A new branch that exists
- **WHEN** the lease is empty and `origin` holds the branch
- **THEN** `publish_patch` raises `GitOperationError`, and the branch stays

#### Scenario: A second publish
- **WHEN** the lease holds the new tree already
- **THEN** `publish_patch` gives the lease back and pushes nothing

### Requirement: One shared model conflict step settles remaining stops
The shared rebase helper SHALL run generated-document and lockfile rules first. For each other unmerged path it SHALL give the model conflict resolver the text that `git merge-file` writes from the index stages, with a number at each conflict block, the sides that hold the file and the change `plan_scope`, without GitHub credentials in the environment. The resolver SHALL give back one side or a text for each block, and the helper SHALL keep each byte outside the blocks as git merged it.

#### Scenario: Model receives conflict inputs and resolves rebase
- **WHEN** a test creates a source-file conflict in a temporary repository and runs the agent phase with a fake model
- **THEN** the model receives the conflicted path, a block with the `ours`, `base` and `theirs` texts, and the change `plan_scope`, the environment holds no GitHub token, and `rebase --continue` finishes

#### Scenario: A short conflict in a long file
- **WHEN** the two sides change the same line of a file of 5,000 lines, and the fake model gives back that one line
- **THEN** the request holds the file one time, and each other line of the file stays as git merged it

#### Scenario: A reply that does not fit the blocks
- **WHEN** the reply misses a block, names an unknown block, gives a block two times, gives a side together with a text or keeps a conflict marker
- **THEN** the model gets the reason one time, and a second such reply leaves the stop unsettled

#### Scenario: A file that one side deleted
- **WHEN** one side deleted the file and the model takes that side
- **THEN** the helper deletes the file, and the other side keeps the file with the text of that side

#### Scenario: A conflict that is not in the text
- **WHEN** git reports a conflict of a file whose text merges with no conflict, such as a file that one side renamed and the other side deleted
- **THEN** the request holds the full file as one block, and the file ends with the side that the model takes

#### Scenario: A conflict whose index stages do not hold the two sides
- **WHEN** the two sides rename one file to different names, a renamed file meets a new file of the same name, or a file meets a folder of the same name
- **THEN** the stop stays unsettled with the message of git, and the model gets no request

#### Scenario: Line ends and bytes outside the blocks
- **WHEN** a file has CRLF line ends, bytes that are no UTF-8 text or no newline at its end
- **THEN** those bytes stay, and the text of the reply gets the line ends of the file

#### Scenario: Generated files use rules before the model
- **WHEN** a rebase stops on a generated document and `uv.lock`
- **THEN** the step settles those files with `--ours` and `uv lock` without invoking the conflict model

### Requirement: Stalled alert omits tracker
`is_stalled` SHALL return false for an open item whose `is_tracker` is true, so `devops_cli_roadmap_stalled_items` and `RoadmapServiceItemStuck` count no tracker. A parent whose sub-issues are all closed is no tracker and keeps its stall check.

#### Scenario: A tracker over the stall limit
- **WHEN** a tracker with the label `type/epic`, or with an open sub-issue, has a phase age over `roadmap.stall.hours`, no running unit and no claim, with or without a refine wait
- **THEN** `is_stalled` returns false

#### Scenario: A parent with only closed sub-issues
- **WHEN** a parent whose sub-issues are all closed has the same facts and no person cause
- **THEN** `is_stalled` returns true

#### Scenario: The gauge counts no tracker
- **WHEN** `get_item_age_metrics` reads one old open tracker and no other item
- **THEN** the stalled count of the phase of the tracker is 0

### Requirement: An open item older than the issue lead time p85 counts as aging in its phase
`get_item_age_metrics` SHALL compute the 7-day completed-issue lead time p85 from `store.items()` without sending any new GitHub request, count each open item whose age from `created_at` is above p85 as aging in its phase, and emit `devops_cli_roadmap_aging_items` by `repo` and `phase`. When the last 7 days hold no completed issue, `aging_count` MUST be `None` and the round MUST emit no `devops_cli_roadmap_aging_items` series.

#### Scenario: Open items above and below the 7-day p85
- **WHEN** `get_item_age_metrics` runs over a store whose completed issues of the last 7 days have lead times of 1 h to 20 h (p85 = 17 h), with one open item created 18 h ago in `ready` and one created 16 h ago in `new`
- **THEN** `ready` has `aging_count` 1, `new` has `aging_count` 0, and `_emit_item_phases` emits `devops_cli_roadmap_aging_items` with those values and `repo` and `phase` labels

#### Scenario: No completed issue in the last 7 days
- **WHEN** `get_item_age_metrics` runs over a store with open items and no issue closed as `completed` in the last 7 days
- **THEN** each `ItemPhaseMetric` has `aging_count` set to `None` and `_emit_item_phases` emits no `devops_cli_roadmap_aging_items` series

### Requirement: A stage throttle wait is not stalled
`is_stalled` SHALL return false for a due Ready item when the stage selection leaves it out only because higher-priority items fill the stage run limit or the Planned queue is at `roadmap.stage.planned_limit`. The check SHALL use the same stage selection as `devops roadmap explain`.

#### Scenario: Ready item behind the stage run limit
- **WHEN** a Ready item passes the stage filter and rules, a stage selection with limit 3 leaves it out because 3 higher-priority items come first, and its phase age, running units, claim and person cause are those of a stalled item
- **THEN** `is_stalled` returns false, `stalled_items` omits it, and the stalled count of the phase is 0

#### Scenario: Ready item behind the Planned limit
- **WHEN** the count of open Planned items is at `roadmap.stage.planned_limit`, a Ready item has priority `P2-Medium`, passes the stage filter and rules, and has the other facts of a stalled item
- **THEN** `is_stalled` returns false, `stalled_items` omits it, and the stalled count of the phase is 0

### Requirement: An implement throttle wait is not stalled
`is_stalled` SHALL return false for a due item when the implement selection leaves it out only because higher-priority items fill the implement run limit. The check SHALL use the same implement selection as `devops roadmap explain`.

#### Scenario: Planned item behind the implement run limit
- **WHEN** a Planned item passes the implement filter and rules, the implement selection with limit 1 leaves it out because a higher-priority item comes first, and it has the other facts of a stalled item
- **THEN** `is_stalled` returns false, `stalled_items` omits it, and the stalled count of the phase is 0

### Requirement: A rule failure stays stalled
`is_stalled` SHALL return true for a due item when the job selection leaves it out because a rule fails, not because of a limit. A stage retry wait from `stage.failed_at` SHALL keep the item stalled.

#### Scenario: Ready item left out by a stage rule
- **WHEN** a Ready item is due for stage, the stage selection leaves it out because a rule fails, and it has the other facts of a stalled item
- **THEN** `is_stalled` returns true, `stalled_items` includes it, and the stalled count of the phase is 1

#### Scenario: Ready item with a failed stage unit
- **WHEN** the job record holds `stage.failed_at` younger than the retry wait of its class, no unit runs, and the item has the other facts of a stalled item
- **THEN** `is_stalled` returns true, `stalled_items` includes it, and the stalled count of the phase is 1

### Requirement: An item with an open dependency is not stalled
`is_stalled` SHALL return false for an item whose Dependencies section or quoted dependency title names an open issue, by the same rule that the stage and implement jobs use. An item with no open dependency that meets the other stall conditions SHALL remain stalled.

#### Scenario: An item with an open dependency
- **WHEN** an item is older than `roadmap.stall.hours` with no running unit, no claim and no person cause, and its Dependencies section names an open issue
- **THEN** `is_stalled` returns false, `stalled_items` omits the item, and the stalled count of its phase is 0

#### Scenario: An item with a closed dependency
- **WHEN** the same item names an issue that is closed
- **THEN** `is_stalled` returns true and `stalled_items` includes the item

#### Scenario: A real stall with no dependency
- **WHEN** an item is older than `roadmap.stall.hours` with no running unit, no claim, no person cause and no open dependency
- **THEN** `is_stalled` returns true and the stalled count of its phase is 1

### Requirement: The alternatives key is a person cause only until refine is done
`has_person_cause` SHALL count `refine.alternatives_asked` only while the item is New, or has no status, and `refine.next_step` is not `ready` (#11316).

#### Scenario: New item with the key
- **WHEN** a New item holds `refine.alternatives_asked` and refine did not end with the next step `ready`
- **THEN** `has_person_cause(item)` returns true

#### Scenario: Ready item with the key
- **WHEN** a Ready item holds `refine.alternatives_asked` and no other person cause
- **THEN** `has_person_cause(item)` returns false, `due_jobs(item)` holds `stage`, and `is_stalled(item)` returns true after the stall limit

### Requirement: A wait for a recorded date is no stall
For an item in the phase `new`, `judged` or `researched` that refine left with `refine.next_step` = `date` on its present text (`refine.body_hash`), `is_stalled` SHALL measure the stall time from `refine.wait_until` when that is later than the start of the phase. The metric, `devops roadmap inbox --kind stalled` and `RoadmapServiceItemStuck` use this check.

#### Scenario: The date is ahead
- **WHEN** the phase age of an item is over `roadmap.stall.hours` and its `refine.wait_until` is ahead, with or without a verdict of the alternatives check
- **THEN** `is_stalled` returns false, and `stalled_items` and the stalled and parked counts of `get_item_age_metrics` leave the item out

#### Scenario: No job takes the item after the date
- **WHEN** `refine.wait_until` is more than `roadmap.stall.hours` ago and the record did not change
- **THEN** `is_stalled` returns true

#### Scenario: The recorded wait is not in force
- **WHEN** the item is Ready, or its text changed after the round that recorded the date, or `refine.next_step` is another step
- **THEN** `is_stalled` measures the phase age, as for an item with no recorded date

### Requirement: A wait for a command of an agent keeps its stall check
`is_stalled` SHALL measure the phase age of an item whose `refine.next_step` is `agent`, also before `refine.agent_latest_start`: no job runs the command and no date ends the wait.

#### Scenario: Nobody runs the command
- **WHEN** an item with `refine.next_step` = `agent` has a phase age over `roadmap.stall.hours`, no claim and no running unit
- **THEN** `is_stalled` returns true

### Requirement: The issue of the stall alert is not stalled
`is_stalled` SHALL return false for an issue that the incident step wrote with the class `warning:RoadmapServiceItemStuck`, so the issue of the alert does not keep its own alert on. The issue of each other alert SHALL keep its stall check. The metric, `devops roadmap inbox --kind stalled` and `RoadmapServiceItemStuck` use this check.

#### Scenario: The issue of the stall alert
- **WHEN** an open issue of the incident step has the class `warning:RoadmapServiceItemStuck`, `refine.next_step` = `agent` and a phase age over `roadmap.stall.hours`
- **THEN** `is_stalled` returns false, and `stalled_items` and the stalled count of `get_item_age_metrics` leave the issue out

#### Scenario: The issue of another alert
- **WHEN** the class is `warning:ArgoWorkflowFailed` and the other facts are the same
- **THEN** `is_stalled` returns true, and `stalled_items` and the stalled count hold the issue

#### Scenario: An issue that quotes the class
- **WHEN** the text of a person holds the marker of the class and does not start with the heading of the incident step
- **THEN** `is_stalled` measures the phase age, as for each other item

### Requirement: Publish refuses a branch with a commit that touches the brain folder
`publish_branch` SHALL refuse a branch when a commit between the default branch and its tip adds, changes or deletes a path of `.brain/`, also when the whole change holds no such path. The error SHALL name each path or each commit, and no text of the file. The branch on `origin` SHALL stay as it was.

#### Scenario: A file that a later commit deletes
- **WHEN** one commit of the agent adds `.brain/notes.md` and the next one deletes it
- **THEN** `publish_branch` raises `PublishRefusedError` with the commit and pushes nothing

#### Scenario: The end of the item
- **WHEN** an implement run ends with such a branch
- **THEN** the item stops at the step `push` with the error `PublishRefusedError`, and the stop comment names the cause
