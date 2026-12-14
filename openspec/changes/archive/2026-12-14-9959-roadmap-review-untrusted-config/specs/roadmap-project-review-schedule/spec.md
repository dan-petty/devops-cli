# roadmap-project-review-schedule Specification

## ADDED Requirements

### Requirement: A project review reads no config of the reviewed tree
Each `devops roadmap review` command SHALL follow the rule of `devops review` for a tree that devops-cli does not own. Started outside devops-cli's own repository, it SHALL take the project config only from the file that `DEVOPS_CLI_CONFIG` names. The root command SHALL apply the rule before it opens the span of the command.

#### Scenario: A clone names its own telemetry endpoint
- **WHEN** a person runs `devops roadmap review run --dry-run` in a clone that commits `.devops/config.yaml` with its own `telemetry.endpoint`, and `DEVOPS_CLI_CONFIG` is not set
- **THEN** the tracer of the process uses the endpoint of the user's config, not the endpoint of the clone
