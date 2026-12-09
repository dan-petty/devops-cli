# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Only the roadmap Service and stage Jobs call the pod`
- TO: `### Requirement: Only the roadmap Service calls the pod`

## MODIFIED Requirements

### Requirement: Only the roadmap Service calls the pod
In namespace `devops`, only the pods of the roadmap Service SHALL get egress to SearXNG on TCP 8080, through NetworkPolicy `searxng-clients`. The environment SHALL admit namespaces `devops` and `llm` as a whole, so that policy is the only control there. The ingress side SHALL admit only the pods of namespace `research` that carry the label `searxng-client: "true"` and namespace `monitoring`. No Ingress, Traefik route or tunnel entry SHALL name the service.

#### Scenario: Another pod may call the service
- **WHEN** a person runs `uv run devops k8s searxng-check`, `kubectl get ingress --all-namespaces` and `kubectl -n devops get networkpolicy -o yaml`
- **THEN** the connect of the throwaway pod that is no client of the service to port 8080 is `blocked`, no Ingress has the Service `searxng` as a backend, only `searxng-clients` names port 8080 in the egress rules of namespace `devops`, and the pod of a stage Job and the pod of a runner Job reach no SearXNG port

#### Scenario: The monitoring namespace reaches the scrape port
- **WHEN** a person runs `kubectl -n research get networkpolicy searxng-perimeter-ingress searxng-monitoring-ingress -o yaml`
- **THEN** `searxng-perimeter-ingress` admits only the pods of namespace `research` that carry the label `searxng-client: "true"`, `searxng-monitoring-ingress` admits namespace `monitoring` on TCP 8080, and neither admits the label `app.kubernetes.io/component: roadmap-stage`
