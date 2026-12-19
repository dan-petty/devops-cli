## MODIFIED Requirements

### Requirement: The environment names the caller of a usage error
The caller of a usage-error record SHALL be `mcp` for an MCP tool call, else `agent` when `detect_agent` finds an agent marker such as `AI_AGENT`, else `service` when `KUBERNETES_SERVICE_HOST` is set, else `ci` when `CI` or `GITHUB_ACTIONS` is set, else `person`. The agent tool SHALL come from the agent name, and the implement job SHALL set `AI_AGENT=devops-implement`. A child process SHALL record the caller of its parent, because it inherits the environment.

#### Scenario: An agent runs the command
- **WHEN** `AI_AGENT` is `claude-code_2-1-322_agent` and the command stops on a usage error
- **THEN** the ledger line has the caller `agent` and the agent tool `claude_code`

#### Scenario: A pod of the Service runs the command
- **WHEN** The test `test_the_markers_of_the_environment_name_the_caller` in `tests/telemetry/test_usage_errors.py` sets `KUBERNETES_SERVICE_HOST` and the command stops on a usage error
- **THEN** the ledger line has the caller `service`

#### Scenario: A person runs the command
- **WHEN** no agent, cluster, CI or MCP marker is set
- **THEN** the ledger line has the caller `person` and no agent tool
