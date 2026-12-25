# Spec Delta

## ADDED Requirements

### Requirement: A retry restarts an ended fix-conflict unit
When a comment `implement: retry` clears a stop, the clear SHALL restart the count of attempts of each fix-conflict unit of the item that ended without resolving, with the same rule as an ended fix-checks unit. The clear SHALL keep a fix-conflict unit whose outcome resolved. The next watch row round SHALL create the next attempt as a new Job.

#### Scenario: A retry starts one new fix-conflict Job
- **WHEN** a delivery draft head conflicts with its base, has one failed required check, its fix-conflict unit ended without resolving, and `implement: retry` cleared the stop
- **THEN** the next watch row round creates one new fix-conflict Job for that head, the following round creates no second Job, and the item is not stopped again

#### Scenario: A second end of the restarted unit stops the item again
- **WHEN** the restarted fix-conflict unit ends a second time with the failure class `oom` in a watch-row test
- **THEN** the next watch row round sets the item to `Blocked` with the class `oom` and one new stop comment

#### Scenario: A resolved fix-conflict unit stays resolved
- **WHEN** the fix-conflict unit of the head and base holds the outcome `resolved` or `no_conflict`, and `implement: retry` clears the stop
- **THEN** the clear keeps that unit and the next watch row round creates no fix-conflict Job for it

### Requirement: Conflict end uses the unit record
The watch row SHALL decide whether a fix-conflict unit ended from `fix_conflict.units` for `<pull>:<base>:<head>`. It SHALL NOT compare `fix_conflict.key` with `<base branch>:<head>` and SHALL NOT decide the end from `fix_conflict.result`.

#### Scenario: A non-resolved unit record ends the conflict
- **WHEN** `fix_conflict.key` holds `<base commit>:<head>`, `fix_conflict.result` is `failed`, and the unit record for `<pull>:<base branch>:<head>` holds the outcome `failed`
- **THEN** `conflict_unit_ended` returns true

#### Scenario: A resolved unit record is not ended by the key
- **WHEN** `fix_conflict.key` holds `<base branch>:<head>` or `<base commit>:<head>`, `fix_conflict.result` is `failed`, and the unit record for `<pull>:<base branch>:<head>` holds the outcome `resolved`
- **THEN** `conflict_unit_ended` returns false
