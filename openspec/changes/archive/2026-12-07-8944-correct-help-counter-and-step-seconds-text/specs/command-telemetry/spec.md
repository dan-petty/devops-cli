# Spec Delta

## MODIFIED Requirements

### Requirement: Help requests are counted
A help request of a leaf command SHALL increment `devops_cli_help_requests_total` by 1 with `command_path` and `caller` labels. The help of a group, also a group with no command, SHALL NOT increment it, so that group help starts with no telemetry (#5450).

#### Scenario: Leaf help request from an agent
- **WHEN** `devops pr create -h` runs with an agent marker
- **THEN** `devops_cli_help_requests_total` increases by 1 with `command_path` `pr create` and `caller` `agent`

#### Scenario: Group help from an agent
- **WHEN** `devops gh -h` runs with an agent marker
- **THEN** `devops_cli_help_requests_total` has no new point
