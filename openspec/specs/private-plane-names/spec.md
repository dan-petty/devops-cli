# private-plane-names Specification

## Purpose
The names that `devops` reads for the private plane, which agentgateway serves (ADR 0078).

## Requirements

### Requirement: The private plane is read from agentgateway
`devops` SHALL read the routes, the request metrics and the tunnel Service of the private plane from agentgateway.

#### Scenario: A start page description on an HTTPRoute
- **WHEN** an `HTTPRoute` with a `gethomepage.dev/description` annotation names a Service
- **THEN** `devops k8s catalog` gives that description to the service of the backend

#### Scenario: Tunnel sync with no Service
- **WHEN** `devops cloudflare tunnel configurations sync` runs without `--service`
- **THEN** each hostname goes to `http://private.ingress.svc.cluster.local:8080`
