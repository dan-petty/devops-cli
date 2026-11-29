## MODIFIED Requirements

### Requirement: Deterministic proposal classification and thresholds
Each group SHALL receive one class in priority order `resolved`, `hinted`, `passthrough_candidate`, `alias_candidate`, `flag_candidate`, `feature_candidate`, `help_candidate`. `is_proposal` SHALL be `true` only when the group meets both `telemetry.usage_errors_min_count` (default `5`) and `telemetry.usage_errors_min_days` (default `3`), while groups below the threshold remain in the output.

#### Scenario: Below threshold remains visible
- **WHEN** a group has 4 errors across 4 days or 5 errors across 2 days under default thresholds
- **THEN** `is_proposal` is `false` and the group stays in the ranked output

#### Scenario: Unknown command under a registry group
- **WHEN** `build_usage_error_report` evaluates `unknown_command` records for a group matching a registry devops path (with leading `devops` removed) that is not excluded by `NEVER_WRAPPED`
- **THEN** the group receives `passthrough_candidate` after `hinted` and before `alias_candidate`

#### Scenario: Never-wrapped verb excluded at call time
- **WHEN** the command matches a `NEVER_WRAPPED` verb read from `devops_cli.core.passthrough` at call time or the record kind is `unknown_option`
- **THEN** the group SHALL NOT receive `passthrough_candidate`
