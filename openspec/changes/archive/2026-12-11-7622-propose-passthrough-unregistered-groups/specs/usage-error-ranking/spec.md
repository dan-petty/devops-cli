## ADDED Requirements

### Requirement: Pass-through proposals for mapped tool groups
`build_usage_error_report` SHALL read `GROUP_TOOLS` from `devops_cli.core.passthrough` at call time with no second list, classify an `unknown_command` group matching a `GROUP_TOOLS` prefix (and not excluded by `NEVER_WRAPPED`) as `passthrough_candidate`, set `suggestion` to the mapped tool name, set `is_proposal` from the configured count and day thresholds, and emit no pass-through proposal for groups outside `REGISTRY` and `GROUP_TOOLS`.

#### Scenario: Mapped group meets or falls below thresholds
- **WHEN** `build_usage_error_report` replays `unknown_command` records under each group in `GROUP_TOOLS` at 5 errors across 3 days and at 4 errors across 3 days
- **THEN** both rows receive `passthrough_candidate` and the mapped tool name in `suggestion`, with `is_proposal` `true` at 5/3 and `false` at 4/3 while remaining in ranked output

#### Scenario: Runtime mutation of `GROUP_TOOLS` updates suggestion
- **WHEN** a test sets `devops_cli.core.passthrough.GROUP_TOOLS["k8s"]` to a sentinel name and replays `unknown_command` records under `k8s` at 5 errors across 3 days
- **THEN** the row receives `passthrough_candidate`, `is_proposal` `true`, and the sentinel name in `suggestion`

#### Scenario: Unmapped group receives no pass-through proposal
- **WHEN** `build_usage_error_report` replays `unknown_command` records under `tui` at 5 errors across 3 days
- **THEN** the row does not receive `passthrough_candidate` and keeps its existing class with no tool suggestion
