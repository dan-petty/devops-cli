## REMOVED Requirements

### Requirement: The server pod reads the token from its Secret
**Reason**: Rename scenario heading to remove the static file-read census title while keeping the live `kubectl get` check (#6083).
**Migration**: Replaced below by `Server pod reads token from Secret mcp-server`.

## ADDED Requirements

### Requirement: Server pod reads token from Secret mcp-server
Deployment `mcp-server` SHALL set the variable `DEVOPS_CLI_MCP_TOKEN` with a `secretKeyRef` to the key `DEVOPS_CLI_MCP_TOKEN` of Secret `mcp-server`. A `secretKeyRef` of a manifest under `k8s/` to a Secret of the table SHALL name a key of that row.

#### Scenario: Server pod exposes token Secret from mcp-server
- **WHEN** a person runs `kubectl -n devops get deployment mcp-server -o yaml` on the cluster
- **THEN** its container env holds the variable with that `secretKeyRef`
