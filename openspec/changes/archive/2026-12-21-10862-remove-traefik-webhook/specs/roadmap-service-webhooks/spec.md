## MODIFIED Requirements

### Requirement: The runbook counts each answer of the route, the 429 of the rate limit included
The subsection Webhook route of `docs/CLUSTER.md` SHALL count the answers of the route with `agentgateway_requests_total`, which the public Gateway counts for each request, so that the count includes each HTTP 429 of the rate limit.

#### Scenario: An operator counts the answers of the route
- **WHEN** an operator reads the query of the subsection Webhook route in `docs/CLUSTER.md`
- **THEN** the query is `sum by (status) (increase(agentgateway_requests_total{route="devops/roadmap-service"}[15m]))`
- **AND** the route in the query is the HTTPRoute `devops/roadmap-service`, as `<namespace>/<name>`

### Requirement: The webhook route is on the public Gateway of agentgateway
`k8s/devops/roadmap-service/route.yaml` SHALL declare an `HTTPRoute` with parent Gateway `public` in `ingress-public`, one explicit host and the path `/webhooks/github`, and an `AgentgatewayPolicy` with a rate limit keyed on `Cf-Connecting-Ip`, a body limit of 25 MiB and a request timeout. The folder `k8s/devops/roadmap-service` SHALL hold no Ingress and no `traefik.io` Middleware.

#### Scenario: The route keeps the limits of the Traefik route
- **WHEN** the manifest `route.yaml` is read
- **THEN** the bucket is 60 requests, the body limit is 25 MiB and the timeout is 10 seconds

#### Scenario: The folder has no Traefik object
- **WHEN** the manifests of `k8s/devops/roadmap-service` are read
- **THEN** none is an Ingress or a `traefik.io` Middleware
- **AND** the network policy `roadmap-service-ingress` has no rule on a Traefik pod

## REMOVED Requirements

### Requirement: Traefik limits the deliveries of the product webhook route
**Reason**: The Cloudflare tunnel sends the webhook traffic to the public Gateway, and the AgentgatewayPolicy of `route.yaml` holds the limits (#10862).
**Migration**: The requirement "The webhook route is on the public Gateway of agentgateway" holds the limits.

### Requirement: Webhook Ingress enforces per-client concurrency and body size limits at Traefik
**Reason**: The Middlewares and the Ingress are deleted (#10862). The AgentgatewayPolicy limits the rate, the body size and the time of a request (ADR 0079).
**Migration**: The requirement "The webhook route is on the public Gateway of agentgateway" holds the limits.

### Requirement: Webhook ingress routes exclusively through traefik-public in ingress-public
**Reason**: Traefik public has no route. The route uses the Gateway `public` in `ingress-public`, and the Service admits only the Gateway pods.
**Migration**: The requirement "The Service admits the pods of the public Gateway" holds the rule of the network policy, and the pod label `public-ingress-target: "true"` stays.
