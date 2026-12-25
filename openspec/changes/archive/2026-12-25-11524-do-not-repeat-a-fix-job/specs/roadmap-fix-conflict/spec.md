# Spec Delta

## ADDED Requirements

### Requirement: A fix-conflict unit follows the lost rule of a fix round
The fix-conflict row SHALL use the lost rule of `roadmap-fix-checks` for the next attempt of a unit. An outcome `none` with no failure class or with a class whose action in `ACTION_BY_CLASS` is `retry` SHALL get the next attempt after the wait and within `roadmap.implement.continuations_per_item`. An outcome `none` with a class whose action is another action, such as `oom` with `raise_limit`, SHALL end the unit.

#### Scenario: A fix-conflict unit that ended for its memory gets no next attempt
- **WHEN** the Job of a fix-conflict unit ended with no result line and the end of its pod gives the class `oom`
- **THEN** the watch row records the outcome `none` and the class `oom`, and it creates no other Job for that unit after the wait

#### Scenario: A fix-conflict unit with a retry-class failure gets its next attempt
- **WHEN** the Job of a fix-conflict unit ended with no result line and the end of its pod gives the class `ci_infra`
- **THEN** the watch row creates attempt 2 after the wait
