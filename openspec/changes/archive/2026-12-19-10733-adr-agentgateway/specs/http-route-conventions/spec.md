# http-route-conventions

## ADDED Requirements

### Requirement: A route moves to the Gateway API with its plane
A plane that agentgateway serves SHALL use `HTTPRoute` objects for its routes, and SHALL NOT gain a new `Ingress` or `IngressRoute`.

#### Scenario: A new route on a moved plane
- **WHEN** an agent adds a route to a plane that has moved
- **THEN** the route is an `HTTPRoute` that names the `Gateway` of the plane
