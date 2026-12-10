# Proposal: #9295

## Why

`k8s/devops/roadmap-service/ingress.yaml` still routes public webhook deliveries through private `ingressClassName: traefik` (`kube-system`), and `k8s/devops/roadmap-service/networkpolicy.yaml` admits TCP 8000 from `kube-system` Traefik pods (#9295). Now that `dan-petty/homelab#1225` deploys the isolated `ingress-public` namespace and `traefik-public` controller (ADR 0064), `roadmap-service` must cut over to `traefik-public` so private Traefik serves zero public webhook traffic.

## What Changes

This change alters observable Kubernetes manifests (`k8s/devops/roadmap-service/ingress.yaml`, `k8s/devops/roadmap-service/deployment.yaml`, and `k8s/devops/roadmap-service/networkpolicy.yaml`) and therefore carries a spec delta under `roadmap-service-webhooks`:

- Switch `spec.ingressClassName` in `k8s/devops/roadmap-service/ingress.yaml` from `traefik` to `traefik-public`.
- Add pod template label `public-ingress-target: "true"` in `k8s/devops/roadmap-service/deployment.yaml` so `traefik-public-egress` in `ingress-public` reaches port 8000.
- Update `k8s/devops/roadmap-service/networkpolicy.yaml` so port 8000 admits traffic only from namespace `ingress-public` pods labeled `app.kubernetes.io/name: traefik` (the label emitted by the upstream Traefik Helm chart deployed as `traefik-public`).
- Update `docs/CLUSTER.md` (`Webhook route`) to document the `traefik-public` route, `public-ingress-target: "true"` label, and `ingress-public` NetworkPolicy peer.

This change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-service-webhooks`: routes webhook traffic through `ingressClassName: traefik-public` in namespace `ingress-public`, labels the `roadmap-service` pod with `public-ingress-target: "true"`, and restricts port 8000 ingress to `ingress-public` Traefik pods.

## Impact

- `k8s/devops/roadmap-service/ingress.yaml`
- `k8s/devops/roadmap-service/deployment.yaml`
- `k8s/devops/roadmap-service/networkpolicy.yaml`
- `docs/CLUSTER.md`

## Feasibility

Confirmed against `dan-petty/infra` `v0.39.0`, `dan-petty/homelab` `main`, and Traefik v3.3 source:

- `dan-petty/infra` `v0.39.0` (`k8s/bases/public-ingress-middlewares/networkpolicy.yaml`, `helm/traefik/values-public.yaml`, `k8s/bases/otel-ingest/networkpolicy.yaml`) confirmed that `traefik-public` pods in `ingress-public` carry `app.kubernetes.io/name: traefik` (not `traefik-public`), and `traefik-public-egress` reaches only pods carrying `public-ingress-target: "true"` on TCP 4318, 8000, and 8080.
- Traefik v3.3 (`pkg/provider/kubernetes/crd/kubernetes.go`) loads all `Middleware` CRDs via `client.GetMiddlewares()` without `ingressClass` filtering, and the three `roadmap-service-*` Middlewares live in namespace `devops` alongside `Ingress devops/roadmap-service` (satisfying `allowCrossNamespace: false`).
- `dan-petty/infra` `v0.39.0` CEL policy `require-public-ingress-guardrails` passes because `Ingress devops/roadmap-service` attaches `roadmap-service-rate-limit` and declares a non-wildcard host (`hooks.example.com`, patched in `dan-petty/homelab`).

## Existing Tool Considered

Native Kubernetes `Ingress`, `NetworkPolicy`, and pod label selectors cover the cutover without custom code. No internal code is deleted in this change.
