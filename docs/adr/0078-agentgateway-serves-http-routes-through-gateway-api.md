---
status: accepted
date: 2026-12-19
decision-makers: [owner]
issue: 10733
amends: ["0064"]
amended-by: ["0079"]
kind: tool
body-hash: 689b2b095e558c518c61f215197f3401e93c9785b371eeaafbe281de054273be
---

# agentgateway serves HTTP routes through the Gateway API

## Context and Problem Statement

Traefik serves the HTTP routes of the cluster through `Ingress` objects, its own annotations and its `Middleware` kind. The owner wants [agentgateway](https://agentgateway.dev/) in place of Traefik in all repositories of the owner, with one modern convention for routes.

## Decision Drivers

- A standard route interface that does not depend on the controller.
- The same limits and guardrails on the public plane as ADR 0064 sets.
- One data plane for HTTP, model and tool traffic.

## Considered Options

- **agentgateway with the Gateway API**: chosen.
- **Traefik with `Ingress` objects**: rejected, because the owner decided to replace Traefik.

## Decision Outcome

Chosen option: "agentgateway with the Gateway API", because the owner asked for agentgateway, and its Gateway API interface replaces controller annotations with typed objects.

These conventions apply:

- **Routes.** Each route is an `HTTPRoute`. No new `Ingress` or `IngressRoute` follows the move of its plane.
- **Planes.** Each plane has one `Gateway` in its own namespace. The private and the public plane of ADR 0064 stay apart, and the listener of each `Gateway` names the namespaces that can attach a route.
- **Limits.** `AgentgatewayPolicy` sets rate, body size, in-flight, retry and authorization limits. A limit for each client has a key on the client address that the edge sets.
- **Headers.** `HTTPRoute` filters or `AgentgatewayPolicy` set them, from one shared base in `dan-petty/infra`.
- **Guardrails.** The public `Gateway` carries a default rate limit, so each of its routes has one. An admission policy refuses a public `HTTPRoute` with no explicit host. Both exist before the first public route moves.
- **Network policies.** They select the data plane by the Gateway API label `gateway.networking.k8s.io/gateway-name`, not by the name of a controller.
- **Order.** Shared bases, then the private plane, then the public plane. Both controllers run while a plane moves.

The public plane waits for a stable release with [the per-client in-flight limit](https://github.com/agentgateway/agentgateway/pull/3350). Release v1.8.1 does not have it.

### Consequences

- Good, because route objects work with each Gateway API controller.
- Good, because a route and its limits are typed and validated objects, not annotation text.
- Bad, because the controller reads no `Ingress`, so each route and middleware must be written again.
- Bad, because metric names change, so dashboards, alerts and service level objectives must change.
- Bad, because `AgentgatewayPolicy` belongs to agentgateway, so limits do not move with the routes.

### Confirmation

- `kubeconform -strict` validates the `HTTPRoute` and `AgentgatewayPolicy` objects.
- A test of each public route gets HTTP 429 and 413 at its limits.
- `git grep -i traefik` in each repository finds only history and test data.

## Leaving the Tool

Interface: the Kubernetes Gateway API (`Gateway`, `HTTPRoute`). The adapter is the shared base of `dan-petty/infra` that holds the agentgateway release and its policies.

Revisit when: a limit that ADR 0064 requires has no stable agentgateway release, or the project makes no release for 6 months.

Exit cost: a new `GatewayClass`, new policy objects in place of each `AgentgatewayPolicy`, and new metric queries. The `HTTPRoute` objects stay.

## More Information

- Asked for by the owner. Tracked issues: `#10733`, `#10735`, `dan-petty/infra#586`, `dan-petty/homelab#1837`, `dan-petty/homelab#1838`, `dan-petty/danielpetty.com#328`.
- Service patterns: [docs/SERVICE_PATTERNS.md](../SERVICE_PATTERNS.md#1-ingress-and-webhooks).

## Status History

- 2026-12-20: The public plane no longer waits for a release with the in-flight limit for each client (ADR 0079).
