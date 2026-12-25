## MODIFIED Requirements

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

## ADDED Requirements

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
