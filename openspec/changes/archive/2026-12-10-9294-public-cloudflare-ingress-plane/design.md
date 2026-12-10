# Design

## Decisions

1. **Backwards-compatible Traefik edge middlewares in `k8s/devops/roadmap-service/`**: Add `roadmap-service-in-flight` (`inFlightReq`, `amount: 20`, keyed on `Cf-Connecting-Ip`) and `roadmap-service-body-limit` (`buffering`, `maxRequestBodyBytes: 26214400`, `memRequestBodyBytes: 2097152`) to `k8s/devops/roadmap-service/middleware.yaml` and chain them in `k8s/devops/roadmap-service/ingress.yaml`. These work on both the current `traefik` controller and the future `traefik-public` controller without breaking live webhook deliveries before `dan-petty/homelab#1225` deploys `ingress-public`.
2. **ADR 0064 documents the cross-repo public ingress architecture**: Capture the owner-approved split plane (`ingress-public`, `otel-ingest`, `public-*`), OpenTofu Cloudflare management, Access Service Tokens + origin bearer auth for telemetry, and CIS 2.0 k3s hardening baseline in `docs/adr/0064-public-ingress-uses-an-isolated-cloudflare-plane.md` and `docs/SERVICE_PATTERNS.md` (`IN8`).
3. **Defer `ingressClassName: traefik-public` cutover to `#9295`**: Per `CF5` in `docs/SERVICE_PATTERNS.md`, keep `ingressClassName: traefik` and `kube-system/traefik` NetworkPolicy until `dan-petty/homelab#1225` deploys `ingress-public`.

## Rejected alternatives

- **Switch `k8s/devops/roadmap-service/ingress.yaml` to `ingressClassName: traefik-public` in this pull request**: rejected, because `traefik-public` does not yet exist in `dan-petty/homelab` (`dan-petty/homelab#1225`), so Argo CD sync would stop GitHub webhook deliveries immediately (`docs/SERVICE_PATTERNS.md:122`, rule `CF5`).
- **Share `kube-system/traefik` and the private `cloudflared` tunnel for public telemetry and future services**: rejected, because `dan-petty/infra` `k8s/bases/cloudflared/networkpolicy.yaml` permits egress to TCP 6443 and `helm/traefik/values.yaml` enables `api.dashboard: true` and `forwardedHeaders.insecure: true`.
- **Enforce concurrency and body caps only inside Python (`uvicorn`)**: rejected, because `k8s/devops/roadmap-service/deployment.yaml:82` runs `--workers 1`, so rejecting oversized payloads and per-IP concurrency floods at Traefik prevents slow-loris exhaustion before Python handles the connection.
