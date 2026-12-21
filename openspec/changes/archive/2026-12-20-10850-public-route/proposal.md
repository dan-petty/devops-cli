# Proposal: #10850

## Why
The public plane moves from Traefik to agentgateway (ADR 0078). The webhook route of the roadmap Service is the one live public route, and the Gateway must serve it with the limits that the Traefik route has.

## What Changes
- `route.yaml`: an `HTTPRoute` on the Gateway `public` and an `AgentgatewayPolicy` with the rate limit, the body limit and a request timeout.
- `roadmap-service-ingress` admits the pods of the public Gateway.
- ADR 0079 records that a client is bounded by time and rate in place of an in-flight limit.

## Capabilities
- `roadmap-service-webhooks`: the route exists on the public Gateway.

## Impact
The Ingress and the Traefik Middleware objects stay until the tunnel moves, so a delivery finds a route at each step. They go in a later change.

## Feasibility
kubeconform and kube-linter pass on the rendered base. The live limits are checked after the Gateway runs.

## Existing Tool Considered
`AgentgatewayPolicy` sets each limit. Nothing new is built.
