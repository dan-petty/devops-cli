## Context

`dan-petty/homelab#1225` deployed the isolated public ingress plane (`ingress-public` with `cloudflared-public` and `traefik-public`) pinned to `dan-petty/infra` `v0.39.0` per ADR 0064. Cutting `roadmap-service` over requires aligning three manifests with the `ingress-public` network policies:

1. `Ingress devops/roadmap-service` targets `ingressClassName: traefik-public` while preserving `host: hooks.example.com` (tested by the homelab Kustomize JSON patch) and the three `devops/roadmap-service-*` Traefik middlewares.
2. `Deployment devops/roadmap-service` sets `public-ingress-target: "true"` on its pod template so `traefik-public-egress` allows TCP 8000 egress to the pod.
3. `NetworkPolicy devops/roadmap-service-ingress` admits TCP 8000 only from namespace `ingress-public` pods labeled `app.kubernetes.io/name: traefik`.

## Decisions

- **Use `app.kubernetes.io/name: traefik` in `roadmap-service-ingress`**: Matches the actual pod labels deployed by the upstream `traefik` Helm chart in `ingress-public` (same selector used by `cloudflared-public-egress`, `traefik-public-ingress`, `traefik-public-egress`, and `otel-ingest-ingress` in `dan-petty/infra` `v0.39.0`).
- **Add `public-ingress-target: "true"` to `deployment/roadmap-service`**: Required by `traefik-public-egress` in `dan-petty/infra` `v0.39.0` so `traefik-public` reaches only explicitly opted-in public backends.

## Alternatives Rejected

- **Selecting `app.kubernetes.io/name: traefik-public` in `roadmap-service-ingress`**: Rejected because `helm/traefik/values-public.yaml` and `k8s/ingress-public/traefik-public-values.yaml` set no `nameOverride`; Traefik pods carry `app.kubernetes.io/name: traefik`, so selecting `traefik-public` would drop all webhook deliveries.
- **Allowing both `kube-system` and `ingress-public` Traefik in `roadmap-service-ingress`**: Rejected because keeping `kube-system` open defeats the isolation goal of ADR 0064 once `ingress-public` is live.
