## MODIFIED Requirements

### Requirement: Split trigger
The `split` row SHALL select an open, unclaimed item with no tracker, Started state or declined split id, and with the `needs-split` label or a `too-large` stage return or qualifying size-cause stall. The row SHALL also select a half split item: an open, unclaimed item with no Started state and no declined split id, whose record holds `split.plan` and for which at least one part of that plan exists. A half split item needs no label and no cause, and it can be a tracker or hold a milestone.

#### Scenario: A marked item is selected
- **WHEN** An open item that is not a tracker and not Started holds the `needs-split` label, no claim and no declined split id
- **THEN** `devops roadmap split --plan` lists the item and prints the planned parts of the item

#### Scenario: A tracker of its own parts is selected
- **WHEN** a run stopped after the link of part 1 of 3, so the item is a tracker, and a person then removes `needs-split`
- **THEN** the next run takes the item and files parts 2 and 3

#### Scenario: A tracker with no part of the plan is not selected
- **WHEN** a run stopped before the first create, and a person then gives the item a sub-issue
- **THEN** the next run does not take the item

### Requirement: One criterion in one part with one repair
The split planner (`src/devops_cli/roadmap/split/split.py`) with `src/devops_cli/ai/tasks/roadmap_split.md` SHALL allow 1 repair call when deterministic checks fail, assign every parent criterion to exactly one of 2 to 5 acyclic parts, and keep each part's task groups at most 5 `changes` paths. A part whose title or body intake refuses SHALL fail the checks before the first create.

#### Scenario: Exact criterion coverage and repair
- **WHEN** Split runs on a fixture of item #4566 with 3 criteria, or a first reply fails deterministic checks followed by a valid or invalid repair
- **THEN** Valid output assigns each criterion once across 3 acyclic parts; a failed repair files no part

#### Scenario: A title that intake refuses
- **WHEN** part 2 of the first reply has a title summary of 61 characters
- **THEN** the model gets the one repair call, and no part is filed before the repair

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

## ADDED Requirements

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
