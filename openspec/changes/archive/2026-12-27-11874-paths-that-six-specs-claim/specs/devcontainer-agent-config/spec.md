## MODIFIED Requirements

### Requirement: A start of a clone changes no tracked file
`devops devcontainer post-start` SHALL write `.agents/mcp_config.json` with the path of the clone in which it runs. This file SHALL be ignored by Git, so a start in a clone at any path leaves `git status` empty.

#### Scenario: A start in a clone at another path
- **WHEN** a test copies the tracked agent files of the repository to another path, commits them there and runs `devops devcontainer post-start`
- **THEN** `git status --short` prints no line
- **AND** `cwd` of the server in `.agents/mcp_config.json` is the path of that clone
