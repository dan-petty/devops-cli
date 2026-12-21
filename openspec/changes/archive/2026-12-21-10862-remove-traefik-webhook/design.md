# Design

## Decisions
- Delete the objects and keep no copy: the history of git holds them.
- A test fails if an Ingress, a `traefik.io` Middleware or a Traefik pod selector returns in the roadmap-service folder.
- The metric label of the Gateway series is `status`, not `code`.

## Rejected alternatives
- Keep the Ingress as a fallback: Traefik public has no tunnel route, so it could not serve a delivery.
