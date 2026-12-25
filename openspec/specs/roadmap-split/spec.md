# roadmap-split Specification

## Purpose

Split stalled open roadmap items into 2 to 5 smaller non-overlapping sub-issues filed through intake (`devops roadmap split`).

## Requirements

### Requirement: Split trigger
The `split` row SHALL select an open, unclaimed item with no tracker, Started state, declined split id or closed parts on record, and with the `needs-split` label or a `too-large` stage return or qualifying size-cause stall. The row SHALL also select a half split item: an open, unclaimed item with no Started state and no declined split id, whose record holds `split.plan` and for which at least one part of that plan exists. It needs no cause and can be a tracker or hold a milestone.

#### Scenario: A marked item is selected
- **WHEN** An open item that is not a tracker and not Started holds the `needs-split` label, no claim and no declined split id
- **THEN** `devops roadmap split --plan` lists the item and prints the planned parts of the item

#### Scenario: A tracker of its own parts is selected
- **WHEN** a run stopped after the link of part 1 of 3, so the item is a tracker, and a person then removes `needs-split`
- **THEN** the next run takes the item and files parts 2 and 3

#### Scenario: A tracker with no part of the plan is not selected
- **WHEN** a run stopped before the first create, and a person then gives the item a sub-issue
- **THEN** the next run does not take the item

### Requirement: Size causes and non-size filtering
The `split` row SHALL remove non-size causes (`ci_infra`, provider, `refused_tool`, conflict, open dependency, person wait) before recognizing size causes (`plan_defect`/`parser` >= 2 on one text hash, refused plan, implement stop in `limit_reached`/`timeout`/`plan_defect`/`no_change_in_fix`/no repair rounds left, or `FailureLedger` suspend), and SHALL file no part when a plan fits `<= 5` `changes` paths per task group (`under_cap`).

#### Scenario: An infrastructure stop or small plan is not split
- **WHEN** An item with `ci_infra` holds `needs-split`, or an item stopped with `limit_reached` has 2 task groups each with at most 5 `changes` paths
- **THEN** The row files no part and reports `ci_infra` or `under_cap` respectively

### Requirement: One criterion in one part with one repair
The split planner (`src/devops_cli/roadmap/split/split.py`) with `src/devops_cli/ai/tasks/roadmap_split.md` SHALL allow 1 repair call when deterministic checks fail, assign every parent criterion to exactly one of 2 to 5 acyclic parts, and keep each part's task groups at most 5 `changes` paths. A part whose title or body intake refuses, or whose title gives no `type/*` label, SHALL fail the checks before the first create.

#### Scenario: Exact criterion coverage and repair
- **WHEN** Split runs on a fixture of item #4566 with 3 criteria, or a first reply fails deterministic checks followed by a valid or invalid repair
- **THEN** Valid output assigns each criterion once across 3 acyclic parts; a failed repair files no part

#### Scenario: A title that intake refuses
- **WHEN** part 2 of the first reply has a title summary of 61 characters
- **THEN** the model gets the one repair call, and no part is filed before the repair

#### Scenario: A title with no known type
- **WHEN** part 2 of the first reply has the title `Split the parser`, and the repaired reply gives it the type `fix`
- **THEN** no part is filed before the repair, and part 2 holds `type/bug`

### Requirement: Parts are filed through intake as sub-issues and resume from SplitRecordKey
The split SHALL file 2 to 5 parts via intake with source parent `#N`, line `Split from #N.`, dependency `#N`, and `store.add_sub_issue`. It SHALL record `split.input_hash` and `split.plan` before the first create, and `split.parts` and `split.filed_at` after the link of each part. It SHALL clear `split.plan` after the comment on the parent. A milestone item with no part SHALL get a parent reason comment with count `n` and window and zero filed parts.

#### Scenario: Resume after interruption and milestone handling
- **WHEN** A run stops after filing part 2 of 3, or runs on an item in a milestone that has no part
- **THEN** The next run files only part 3; the milestone item gets the reason comment and no parts

#### Scenario: A stop at each write
- **WHEN** a run of 3 parts stops before or after any of its writes, and a second run follows
- **THEN** the issues, their links and records and the comments are the same as after one run with no stop

### Requirement: Plan, dry-run, and run bounds
`--plan` SHALL write nothing to GitHub, `--dry-run` SHALL send zero external requests, and runs SHALL stop at `--limit` items over the repositories of the Service, at 2 items of one repository, at 5 parts per item, at 10 parts per day, at 300,000 tokens per item, and at 0.05 USD per run. A run SHALL file parts of an item only when all its missing parts fit in the 10 parts of the day.

#### Scenario: Plan, dry-run, and item bound
- **WHEN** `split` runs with `--plan`, `--dry-run`, 3 due items, or `--limit 1` over two repositories that each hold a due item
- **THEN** `--plan` writes nothing, `--dry-run` makes zero requests, the 3-item run stops before item 3, and the `--limit 1` run stops after the first item of the first repository

#### Scenario: An item waits until all its parts fit
- **WHEN** 9 parts were filed in the last 24 hours and the due item has 3 parts
- **THEN** the run files no part and reports the daily bound, and a run after the 24 hours files all 3 parts with no second model request

### Requirement: Split fans out over the repositories of the Service
When `--repo` and `--item` are absent, `devops roadmap split` SHALL run for each repository of `service.repos` and SHALL take at most `--limit` items over all repositories, and at most 2 items when `--limit` is absent. `--item` SHALL name an item of one repository: the repository of `--repo`, else the origin of the working folder. When `service.repos` is empty, the command SHALL exit 0 with a message and SHALL send no request.

#### Scenario: Two repositories with a fake store
- **WHEN** `devops roadmap split --plan --limit 2` runs with no `--repo`, in a folder that is not a git checkout, with two repositories in `service.repos` and a fake store
- **THEN** the run reads both repositories, takes at most 2 items in total, and prints the plan of each repository under its own heading

#### Scenario: No limit bounds the whole run
- **WHEN** `devops roadmap split --plan` runs with no `--limit` and two repositories of `service.repos` that each hold 2 due items
- **THEN** the run takes 2 items in total

#### Scenario: An item number names one repository
- **WHEN** `devops roadmap split --plan --item 3` runs with no `--repo`, in a checkout whose origin is one repository of `service.repos`, with two repositories in `service.repos`
- **THEN** the run reads that repository only

#### Scenario: An empty repository list
- **WHEN** `devops roadmap split --plan` runs with an empty `service.repos` and a fake HTTP client
- **THEN** the command exits 0, prints the message that names no repository, and the fake HTTP client records no request

### Requirement: The split row is a CronWorkflow only
The `split` row SHALL hold no place in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`), so `service_lanes()` returns no lane that holds it and CronWorkflow `roadmap-split` is its only schedule, and `docs/roadmap/jobs.md` SHALL name `#4819` for `split` and remove the `#4812` `group` row.

#### Scenario: The lanes and the due table hold no split row
- **WHEN** A test calls `service_lanes()` and reads `DEFAULT_DUE_TABLE`
- **THEN** no lane holds a row named `split` and `DEFAULT_DUE_TABLE` holds no row named `split`

#### Scenario: The split adapter leaves the row table
- **WHEN** `git grep -n '_run_split_adapter' -- src/` runs
- **THEN** it prints no line and exits 1

#### Scenario: The jobs document names the schedule
- **WHEN** `git grep -n -F -e '#4819' -e '#4812' -- docs/roadmap/jobs.md` runs
- **THEN** it prints the `split` line with `#4819` and prints no line with `#4812`

### Requirement: Split part type label from its title

The split job SHALL file each part through intake with the `type/*` label that `CONST_ROADMAP_COMMIT_TYPE_LABELS` maps the part title type to, so that a `task(...)` part is a task and a `fix(...)` part holds `type/bug`.

#### Scenario: A fix part holds the bug type label

- **WHEN** The split job files a part with the title `fix(cli): do y`
- **THEN** The filed item holds `type/bug` with `status/new`, its priority, value and effort fields, and `Item.is_task` is false

#### Scenario: A task part holds the task type label

- **WHEN** The split job files a part with the title `task(research): read the docs of X`
- **THEN** The filed item holds `type/task` and `Item.is_task` is true

### Requirement: A run ends a split with its recorded plan
A run that finds `split.plan` SHALL use that plan with no model request and SHALL file only the parts that do not exist. When no part exists and the input hash changed, the run SHALL make a new plan. The run SHALL NOT read `split.plan` of an item whose author is not trusted.

#### Scenario: No second plan
- **WHEN** a run stopped at the create of part 2, and the text of the item then changed
- **THEN** the next run files parts 2 and 3 of the recorded plan and sends no model request

#### Scenario: A change before the first part
- **WHEN** a run stopped at the create of part 1, and the text of the item then changed
- **THEN** the next run makes a new plan and files its parts

### Requirement: A part that is not on record is found by its marker
The body of each part SHALL start with a hidden marker with the number of the parent, the index of the part and the input hash of the plan. A part exists when `split.parts` names it, or when the body of an open or closed issue of a trusted author starts with its marker. The run SHALL link a part that it finds by the marker when the part has no parent. A create or a link that fails SHALL stop the run with an error.

#### Scenario: A part closes after the stop
- **WHEN** a run stops after the create of part 1, and part 1 then closes
- **THEN** no later run files part 1 again

#### Scenario: An outside account copies a marker
- **WHEN** an issue of an account with no write access starts with the marker of part 2, and part 2 is missing
- **THEN** the run files part 2

#### Scenario: A report quotes a marker
- **WHEN** an issue of a trusted author holds the marker of part 2 in its text, and part 2 is missing
- **THEN** the run files part 2 and does not link that issue

#### Scenario: A link that GitHub refuses
- **WHEN** GitHub answers the link of part 2 with a 502
- **THEN** the run fails with the number of the part, and the next run links the same issue

### Requirement: An item with closed parts is split again only on request
The row SHALL report an item that has its cause, `split.parts` on record and no open part as `skipped` with the reason `parts_closed`, unless the item is half split. No change of the item SHALL start a new split. Only `devops roadmap split --item <n>` SHALL split it again, with no part of the old split.

#### Scenario: All parts are closed
- **WHEN** all parts of an item are closed, the item holds `needs-split`, and a job or a person then changes its labels, its title, its marks, its refine section or its text
- **THEN** the next run reports `parts_closed`, sends no model request and files no part, and its output names the ways on: close the item, file a missing criterion, or split again

#### Scenario: A due item with a higher number
- **WHEN** the 2 items with the lowest numbers have a split that ended, and a third item is due
- **THEN** these 2 items count to no bound of the run, and one run splits the third item

#### Scenario: A stop before the last record
- **WHEN** a run stops between the create and the record of the last part, and all parts then close
- **THEN** the next run records that part, posts the comment and clears `split.plan`, and the run after it reports `parts_closed`

#### Scenario: A ticked criterion
- **WHEN** all parts of an item are closed, the item still holds its cause, and a person ticks a criterion in its text
- **THEN** the next run reports `parts_closed` and files no part

#### Scenario: A split on request
- **WHEN** all parts of an item are closed, the item still holds its cause, and a person runs `devops roadmap split --item <n>` with mode `on`
- **THEN** the run makes a new plan and files all its parts, and a run after a stop ends that split

#### Scenario: A plan that no run can read
- **WHEN** a run stopped after part 1, the plan on record is damaged, and part 1 then closes
- **THEN** the next run reports `parts_closed`, files no part, and its output tells the person to look for missing criteria
