## ADDED Requirements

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
