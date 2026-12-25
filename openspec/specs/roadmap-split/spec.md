# roadmap-split Specification

## Purpose

Split stalled open roadmap items into 2 to 5 smaller non-overlapping sub-issues filed through intake (`devops roadmap split`).

## Requirements

### Requirement: Split trigger
The `split` row SHALL select an open, unclaimed item with no tracker, Started state or declined split id, and with the `needs-split` label or a `too-large` stage return or qualifying size-cause stall.

#### Scenario: A marked item is selected
- **WHEN** An open item that is not a tracker and not Started holds the `needs-split` label, no claim and no declined split id
- **THEN** `devops roadmap split --plan` lists the item and prints the planned parts of the item

### Requirement: Size causes and non-size filtering
The `split` row SHALL remove non-size causes (`ci_infra`, provider, `refused_tool`, conflict, open dependency, person wait) before recognizing size causes (`plan_defect`/`parser` >= 2 on one text hash, refused plan, implement stop in `limit_reached`/`timeout`/`plan_defect`/`no_change_in_fix`/no repair rounds left, or `FailureLedger` suspend), and SHALL file no part when a plan fits `<= 5` `changes` paths per task group (`under_cap`).

#### Scenario: An infrastructure stop or small plan is not split
- **WHEN** An item with `ci_infra` holds `needs-split`, or an item stopped with `limit_reached` has 2 task groups each with at most 5 `changes` paths
- **THEN** The row files no part and reports `ci_infra` or `under_cap` respectively

### Requirement: One criterion in one part with one repair
The split planner (`src/devops_cli/roadmap/split/split.py`) with `src/devops_cli/ai/tasks/roadmap_split.md` SHALL allow 1 repair call when deterministic checks fail, assign every parent criterion to exactly one of 2 to 5 acyclic parts, and keep each part's task groups at most 5 `changes` paths.

#### Scenario: Exact criterion coverage and repair
- **WHEN** Split runs on a fixture of item #4566 with 3 criteria, or a first reply fails deterministic checks followed by a valid or invalid repair
- **THEN** Valid output assigns each criterion once across 3 acyclic parts; a failed repair files no part

### Requirement: Parts are filed through intake as sub-issues and resume from SplitRecordKey
The split SHALL file 2 to 5 parts via intake with source parent `#N`, line `Split from #N.`, dependency `#N`, and `store.add_sub_issue`, recording `split.input_hash`, `split.parts`, and `split.filed_at` before each next filing so interrupted runs resume on remaining parts only; milestone items get a parent reason comment with count `n` and window and zero filed parts.

#### Scenario: Resume after interruption and milestone handling
- **WHEN** A run stops after filing part 2 of 3, or runs on an item in a milestone
- **THEN** The next run files only part 3; the milestone item gets the reason comment and no parts

### Requirement: Plan, dry-run, and run bounds
`--plan` SHALL write nothing to GitHub, `--dry-run` SHALL send zero external requests, and runs SHALL stop at `--limit` items over the repositories of the Service, at 2 items of one repository, at 5 parts per item, at 10 parts per day, at 300,000 tokens per item, and at 0.05 USD per run.

#### Scenario: Plan, dry-run, and item bound
- **WHEN** `split` runs with `--plan`, `--dry-run`, 3 due items, or `--limit 1` over two repositories that each hold a due item
- **THEN** `--plan` writes nothing, `--dry-run` makes zero requests, the 3-item run stops before item 3, and the `--limit 1` run stops after the first item of the first repository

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
