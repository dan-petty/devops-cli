## ADDED Requirements

### Requirement: Webhook ingress routes exclusively through traefik-public in ingress-public
`k8s/devops/roadmap-service/ingress.yaml` SHALL set `spec.ingressClassName: traefik-public`, `k8s/devops/roadmap-service/deployment.yaml` SHALL label the pod template with `public-ingress-target: "true"`, and `k8s/devops/roadmap-service/networkpolicy.yaml` SHALL admit TCP 8000 only from pods labeled `app.kubernetes.io/name: traefik` in namespace `ingress-public` (never from private `kube-system` Traefik).

#### Scenario: Rendered roadmap-service manifests validate and lint cleanly
- **WHEN** `uv run devops k8s validate k8s/devops` and `uv run devops k8s lint k8s/devops` run against the updated manifests
- **THEN** kubeconform and kube-linter pass with zero errors and `uv run devops docs check` passes cleanly
