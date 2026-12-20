# httproute-service-discovery Specification

## Purpose
Find service addresses and check route hosts on a cluster that serves its routes with Gateway API `HTTPRoute` objects.

## Requirements

### Requirement: Service addresses from HTTPRoute objects
`devops` SHALL find the address of a Service from the hostnames of an `HTTPRoute` that names the Service in `backendRefs`.

#### Scenario: A cluster with HTTPRoutes and no Ingress
- **WHEN** URL discovery reads a cluster whose routes are `HTTPRoute` objects
- **THEN** it sets the service URLs from their hostnames

### Requirement: Gitea host from the HTTPRoute
The Gitea check SHALL read the host from `HTTPRoute gitea-ingress` when `Ingress gitea-ingress` is not there.

#### Scenario: No Ingress
- **WHEN** the cluster has the `HTTPRoute` only
- **THEN** the host check passes and names the `HTTPRoute`

### Requirement: HTTPRoute hostnames are patched host fields
The Argo CD gate SHALL accept the placeholder domain in `/spec/hostnames` of an `HTTPRoute` in a patched application.

#### Scenario: Placeholder hostname
- **WHEN** an `HTTPRoute` of a patched application holds the placeholder hostname
- **THEN** the gate accepts that field
