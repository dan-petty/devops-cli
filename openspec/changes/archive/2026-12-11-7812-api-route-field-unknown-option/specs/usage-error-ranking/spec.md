# usage-error-ranking Delta Specification

## ADDED Requirements

### Requirement: Unknown-option proposals name API route fields
`build_usage_error_report` SHALL attach the route field sentence from `api_field_hint` to `UsageErrorRow.suggestion` for `unknown_option` records of covered API commands, without including any argument value.

#### Scenario: Replayed API unknown option names the route field
- **WHEN** `build_usage_error_report` replays a `UsageErrorRecord` with `kind="unknown_option"`, `command_path="prometheus targets list"`, and `name="--stat"`
- **THEN** the resulting report row holds `The option sets the query field state of the route GET /api/v1/targets.`
