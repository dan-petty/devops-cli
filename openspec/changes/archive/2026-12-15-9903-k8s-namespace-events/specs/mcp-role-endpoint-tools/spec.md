# Delta Specification: mcp-role-endpoint-tools

## ADDED Requirements

### Requirement: Namespace events command and planning MCP tool
`devops k8s events --namespace <name>` SHALL list Kubernetes events for one namespace via `CoreV1Api.list_namespaced_event` and exit 0. `CONST_MCP_EXPOSURE_TABLE` SHALL expose `("k8s", "events")` with `read_only=True`, and `TOOLS` SHALL register `k8s_events` with the planning holder.

#### Scenario: Command lists events for one namespace only
- **WHEN** `devops k8s events --namespace devops` runs against a Kubernetes API double holding two events in `devops` and one in `other`
- **THEN** the command prints both `devops` events, omits the `other` namespace event, and exits 0

#### Scenario: Planning-role call dispatches k8s events with namespace
- **WHEN** the planning MCP role calls `k8s_events` with `{"namespace": "devops"}`
- **THEN** the dispatcher records one `("k8s", "events", "--namespace", "devops")` sub-command
