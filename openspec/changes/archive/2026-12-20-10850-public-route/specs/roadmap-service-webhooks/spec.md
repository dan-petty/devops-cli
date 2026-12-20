## ADDED Requirements

### Requirement: The webhook route is on the public Gateway of agentgateway
`k8s/devops/roadmap-service/route.yaml` SHALL declare an `HTTPRoute` with parent Gateway `public` in `ingress-public`, one explicit host and the path `/webhooks/github`, and an `AgentgatewayPolicy` with a rate limit keyed on `Cf-Connecting-Ip`, a body limit of 25 MiB and a request timeout.

#### Scenario: The route keeps the limits of the Traefik route
- **WHEN** the manifest `route.yaml` is read
- **THEN** the bucket is 60 requests, the body limit is 25 MiB and the timeout is 10 seconds

### Requirement: The Service admits the pods of the public Gateway
`roadmap-service-ingress` SHALL admit TCP 8000 from the pods with the label `gateway.networking.k8s.io/gateway-name: public` in `ingress-public`.

#### Scenario: The rule names the Gateway label
- **WHEN** the network policy is read
- **THEN** a rule admits that label
