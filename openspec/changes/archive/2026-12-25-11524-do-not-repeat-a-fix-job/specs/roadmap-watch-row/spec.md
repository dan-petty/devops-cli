# Spec Delta

## MODIFIED Requirements

### Requirement: A stop after a fix round names the class of the last round
When the last round of the fix-checks unit of the head had a failure class, the stop of a delivery draft for a failed check or for the reviews SHALL have that class, and its comment SHALL say that the last fix round ended with that class and pushed no change. The comment SHALL also name the action left of that class in `ACTION_BY_CLASS`, such as `raise_limit` for `oom`. A lost round SHALL give no stop while an attempt of its unit is left.

#### Scenario: The model gateway ended each round
- **WHEN** each fix round of a head whose reviews ask for a fix, or whose `Tests & Coverage` check failed, ends `failed` with the class `provider`
- **THEN** the item stays In Review until the last attempt ended, and the stop then has the class `provider`, and its comment names `provider` and does not say that the last fix changed nothing

#### Scenario: The agent used its limit
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with the class `limit_reached`
- **THEN** the item gets one stop with the class `limit_reached`, after one attempt

#### Scenario: The agent changed nothing
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with no class
- **THEN** the item gets one stop with the class `no_change_in_fix`

#### Scenario: A cancelled check after a fix round
- **WHEN** a fix round of the head ended `failed` with a failure class, and a newer run of the check is cancelled
- **THEN** the item gets one stop with the class `ci_infra`

#### Scenario: A unit that ended for its memory stops the item
- **WHEN** the fix-checks unit of a failed check of a delivery draft ended with the outcome `none` and the class `oom`, and the watch row stops the item
- **THEN** the item is Blocked with the class `oom`, and its stop comment names `oom` and `raise_limit`
