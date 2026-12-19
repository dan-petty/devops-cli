## ADDED Requirements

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
