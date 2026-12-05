# roadmap-split Specification

## Purpose

Split stalled open roadmap items into 2 to 5 smaller non-overlapping sub-issues filed through intake (`devops roadmap split` and the `split` Service row).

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
`--plan` SHALL write nothing to GitHub, `--dry-run` SHALL send zero external requests, and runs SHALL stop at 2 items, 5 parts per item, 10 parts per day, 300,000 tokens per item, and 0.05 USD per run.

#### Scenario: Plan, dry-run, and item bound
- **WHEN** `split` runs with `--plan`, `--dry-run`, or 3 due items
- **THEN** `--plan` writes nothing, `--dry-run` makes zero requests, and the 3-item run stops before item 3

### Requirement: Split row in due table and jobs schedule
The `split` row SHALL use `ServiceRow.SPLIT` in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`) with a due predicate active when a repository holds an eligible `needs-split` item with no running unit, and `docs/roadmap/jobs.md` SHALL name `#4819` for `split` and remove the `#4812` `group` row.

#### Scenario: Due predicate and jobs doc update
- **WHEN** A repository holds a `needs-split` item with no running `split` unit, or docs validation runs
- **THEN** The `split` due predicate returns true, and `docs/roadmap/jobs.md` names `#4819` without `#4812`
