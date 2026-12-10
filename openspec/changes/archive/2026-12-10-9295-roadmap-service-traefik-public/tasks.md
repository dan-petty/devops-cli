## 1. Cut Over roadmap-service to traefik-public

Kind: manifests.

- [x] 1.1 Switch `k8s/devops/roadmap-service/ingress.yaml` to `ingressClassName: traefik-public`, add `public-ingress-target: "true"` to `k8s/devops/roadmap-service/deployment.yaml`, and restrict `k8s/devops/roadmap-service/networkpolicy.yaml` port 8000 to namespace `ingress-public` pods with `app.kubernetes.io/name: traefik`.
  Verification: `$ uv run devops k8s validate k8s/devops && uv run devops k8s lint k8s/devops`
- [x] 1.2 Update `docs/CLUSTER.md` (`Webhook route`) to document `traefik-public`, `public-ingress-target: "true"`, and `ingress-public` NetworkPolicy admission.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- After the next `devops-cli` release syncs into `dan-petty/homelab`, verify a live GitHub webhook ping returns HTTP `200` and `RoadmapServiceWebhookDeliveriesFailed == 0`.
