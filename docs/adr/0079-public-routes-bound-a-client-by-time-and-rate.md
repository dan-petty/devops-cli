---
status: accepted
date: 2026-12-20
decision-makers: [owner]
issue: 10850
amends: ["0078", "0064"]
body-hash: a53033c4bafce3d3fbfc5cf11d84be1c8986d585dbaa30930236e5761fe7ca09
---

# Public routes bound a client by time and rate

## Context and Problem Statement

ADR 0064 limits each public client by rate, by in-flight requests and by body size. ADR 0078 moves the public plane to agentgateway, and it says that the move waits for a release with the in-flight limit for each client ([agentgateway#3350](https://github.com/agentgateway/agentgateway/pull/3350)). That limit is in v1.9.0-alpha.1 only. The latest stable release, v1.8.1, has a limit of concurrent requests for the whole proxy, not for each client. The owner asked on 2026-12-20 to move the public plane with the functions of v1.8.1.

## Decision Drivers

- The move must not wait for a release with no date.
- A client must not hold the slots of the others.
- Each other limit of ADR 0064 stays.

## Considered Options

- **Bound a client with time, rate and body limits, and bound the proxy with one limit of concurrent requests**: chosen.
- **Wait for a stable release with the in-flight limit for each client**: rejected by the owner, because the date is not known.
- **A global rate limit service**: rejected, because it needs a new service and it limits the rate, not the concurrent requests.

## Decision Outcome

Chosen option: "Bound a client with time, rate and body limits", because v1.8.1 has each of these limits for each client, and the limit of concurrent requests of the proxy protects the backends when many clients send at the same time.

- **Rate.** A local bucket for each value of the header `Cf-Connecting-Ip`. A request above it gets HTTP 429.
- **Body.** The route sets the largest body that it accepts. A request above it gets HTTP 413.
- **Time.** A request timeout on each route ends a slow request, so a slot is free after the timeout. A request above it gets HTTP 504.
- **Proxy.** The default policy of the Gateway limits the concurrent requests of one proxy replica. A request above it gets HTTP 503.

### Consequences

- Good, because the public plane moves with a stable release.
- Bad, because one client can hold more slots than the 20 or 50 of ADR 0064 for the length of the timeout. The rate limit bounds how many requests it starts in that time.
- Bad, because each proxy replica counts its own rate limit, so a client gets up to the limit for each replica.

### Confirmation

- A test of the manifests checks the timeout, the body and the rate limit of each public route.
- A live test of each public route gets HTTP 429 and 413 at its limits.

## Leaving the Tool

Revisit when: a stable agentgateway release has the in-flight limit for each client. Then each public route sets it, and the timeout of the route can grow back.

## More Information

- Asked for by the owner. Issues: `#10850`, `#10735`, `dan-petty/infra#593`, `dan-petty/homelab#1838`.
- [ADR 0078](0078-agentgateway-serves-http-routes-through-gateway-api.md), [ADR 0064](0064-public-ingress-uses-an-isolated-cloudflare-plane.md).
