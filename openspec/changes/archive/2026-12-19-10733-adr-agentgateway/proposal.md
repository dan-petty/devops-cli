# Proposal: #10733

## Why
The owner wants agentgateway in place of Traefik in all repositories of the owner. The controller of agentgateway reads no `Ingress`, so the route conventions must change before a manifest moves.

## What Changes
- Add ADR 0078 and amend ADR 0064.
- Change IN8 and add IN9 in `docs/SERVICE_PATTERNS.md`.

## Capabilities
- New: `http-route-conventions`.

## Impact
No manifest and no cluster object changes. `dan-petty/infra#586` and the later items follow these conventions.

## Feasibility
A k3s API server with agentgateway v1.8.1 accepted the `Gateway`, `HTTPRoute` and `AgentgatewayPolicy` objects, and its proxy gave HTTP 429 and 413 at the limits (`dan-petty/infra#587`). Release v1.8.1 has no in-flight limit for each client.

## Existing Tool Considered
agentgateway and the Kubernetes Gateway API. Nothing is built.
