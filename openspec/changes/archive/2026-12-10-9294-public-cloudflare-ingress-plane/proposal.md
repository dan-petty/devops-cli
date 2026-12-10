# Proposal: #9294

## Why

Public webhook traffic currently traverses the same Cloudflare Tunnel and `kube-system` Traefik controller as private administration services, and `k8s/devops/roadmap-service/` enforces only a rate-limit middleware with no in-flight concurrency cap or Traefik-level body size limit (#9294). Remote OTLP telemetry ingestion and future public services need a recorded architecture decision and hardened edge guardrails.

## What Changes

This change alters observable Kubernetes manifests (`k8s/devops/roadmap-service/middleware.yaml` and `k8s/devops/roadmap-service/ingress.yaml`) and therefore carries a spec delta under `roadmap-service-webhooks`:

- Adds Traefik `inFlightReq` (`roadmap-service-in-flight`, limit 20 per `Cf-Connecting-Ip`) and `buffering` (`roadmap-service-body-limit`, 25 MiB cap) middlewares to `k8s/devops/roadmap-service/middleware.yaml` and chains them in `k8s/devops/roadmap-service/ingress.yaml`.
- Records ADR 0064 (`docs/adr/0064-public-ingress-uses-an-isolated-cloudflare-plane.md`) for the isolated `ingress-public` and `otel-ingest` namespaces, OpenTofu Cloudflare management, Access Service Tokens for remote telemetry, and CIS 2.0 k3s node hardening.
- Updates `docs/SERVICE_PATTERNS.md` (`IN8`), `docs/CLUSTER.md`, `docs/adr/README.md`, and the ADR token-budget comment in `src/devops_cli/config/constants.py`.

This change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-service-webhooks`: adds Traefik edge concurrency (`inFlightReq`) and body-size (`buffering`) middlewares on the webhook Ingress route.

## Impact

- `k8s/devops/roadmap-service/middleware.yaml`, `k8s/devops/roadmap-service/ingress.yaml`
- `docs/adr/0064-public-ingress-uses-an-isolated-cloudflare-plane.md`, `docs/adr/README.md`
- `docs/SERVICE_PATTERNS.md`, `docs/CLUSTER.md`, `src/devops_cli/config/constants.py`
- Cross-repo follow-up issues handle `dan-petty/infra` templates (`dan-petty/infra#497`, `#498`, `#499`), `dan-petty/homelab` deployment (`dan-petty/homelab#1224`, `#1225`, `#1226`), and the `traefik-public` Ingress cutover (`#9295`).

## Feasibility

Confirmed against tracked manifests and upstream infrastructure templates:

- `k8s/devops/roadmap-service/middleware.yaml` declares only `traefik.io/v1alpha1` `Middleware` `roadmap-service-rate-limit`; `k8s/devops/roadmap-service/ingress.yaml` attaches only that single middleware.
- `dan-petty/infra` (`k8s/bases/cloudflared/networkpolicy.yaml`, `helm/traefik/values.yaml`, `ansible/roles/k3s_server/templates/audit-policy.yaml.j2`) confirmed that the private tunnel allows TCP 6443 egress, private Traefik enables `api.dashboard` and `forwardedHeaders.insecure`, and the current audit policy logs only ConfigMaps.
- `kubectl kustomize k8s/devops | kubeconform -strict` and `devops k8s lint k8s/devops` validate the added Traefik Middleware CRDs locally.

## Existing Tool Considered

Traefik native `inFlightReq` and `buffering` Middleware CRDs, Cloudflare Zero Trust Access Service Tokens, OpenTofu (`cloudflare/cloudflare`), and Kubernetes native CEL `ValidatingAdmissionPolicy` cover every requirement without custom code. No internal code is deleted in this change.
