# Proposal: #10793

## Why
The private tunnel of homelab sends most hostnames to agentgateway. `devops` code still reads Traefik names for that side.

## What Changes
- `devops k8s catalog` reads start page descriptions from `HTTPRoute` too.
- The project review reads the p95 latency and the 5xx share of the Gateway `ingress/private`.
- The default Service of `devops cloudflare tunnel configurations sync` is the Gateway `private`.

## Capabilities
- `private-plane-names` (new).

## Impact
A cluster that has Traefik only must give `--service` to the tunnel sync. The Traefik queries of the review stay for the public side.

## Feasibility
Prometheus of the cluster returns a value for both new queries. The private tunnel already reaches `private.ingress.svc.cluster.local:8080`.

## Existing Tool Considered
None. The change edits the project's own readers.
