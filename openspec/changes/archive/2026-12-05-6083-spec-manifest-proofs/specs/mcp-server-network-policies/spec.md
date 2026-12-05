## REMOVED Requirements

### Requirement: The policies admit the Job pods and the Service
**Reason**: Rename scenario heading to remove the static file-read census title while keeping the live cluster rule (#6083).
**Migration**: Replaced below by `Runner Job access under mcp-server NetworkPolicies`.

### Requirement: Nothing else is open
**Reason**: Rename scenario heading to remove the static file-read census title while keeping the live `kubectl get` proof (#6083).
**Migration**: Replaced below by `Strict port 8001 confinement on mcp-server NetworkPolicies`.

## ADDED Requirements

### Requirement: Runner Job access under mcp-server NetworkPolicies
`mcp-server-ingress` SHALL admit TCP 8001 to the pods of the MCP server from the pods with the label `app.kubernetes.io/name` of `roadmap-service` or of the pod label that `build_job` sets on a Job pod. `mcp-server-clients` SHALL select the same two label values and SHALL admit egress of TCP 8001 to the pods of the MCP server only.

#### Scenario: Runner Job calls the MCP server under the network policies
- **WHEN** a runner Job of the Service calls the MCP server on the cluster
- **THEN** the call reaches the server on TCP 8001

### Requirement: Strict port 8001 confinement on mcp-server NetworkPolicies
Each of the two policies SHALL hold one rule, with TCP 8001 as its only port, and SHALL name no namespace selector and no address block.

#### Scenario: Cluster NetworkPolicy rules allow only port 8001
- **WHEN** a person runs `kubectl -n devops get networkpolicy mcp-server-ingress mcp-server-clients -o yaml` on the cluster
- **THEN** each holds one rule, with port 8001 and a pod selector only
