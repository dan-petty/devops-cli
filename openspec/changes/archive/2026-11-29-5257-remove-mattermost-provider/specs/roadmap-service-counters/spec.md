## RENAMED Requirements
- FROM: `### Requirement: The Service starts the trigger and chat counters at zero`
- TO: `### Requirement: The Service starts the trigger counter at zero`

## MODIFIED Requirements

### Requirement: The Service starts the trigger counter at zero
The Service SHALL create each bounded label set of `devops_cli_service_triggers_total` at zero when it starts. The bounded label sets are: each repository of `service.repos` with each source `webhook` or `poll`.

#### Scenario: The trigger and chat counters exist at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the trigger counter exists at 0 for each repository with the sources `webhook` and `poll`
