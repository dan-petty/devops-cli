---
status: accepted
date: 2026-12-10
decision-makers: [owner]
issue: 9294
amended-by: ["0078", "0079"]
body-hash: 835acac6f48c4794745e40c3a3bd7cd6c1869f1a9c09a6117cfd1502be42b374
---

# Public ingress uses an isolated Cloudflare plane

## Context and Problem Statement

Public webhook traffic enters the cluster through the same Cloudflare Tunnel and Traefik controller that serve private administration services. Remote OpenTelemetry ingestion and future publicly reachable services need an isolated ingress path with zero access to internal administration namespaces, reproducible Cloudflare edge configuration, and CIS-aligned k3s node controls.

## Decision Drivers

- Keep public internet traffic physically isolated from private administration surfaces (`argocd`, `monitoring`, `llm`, `gitea`, `mattermost`, and the Kubernetes API).
- Manage Cloudflare edge tunnels, DNS, WAF custom rules, rate limits, and Access policies as version-controlled OpenTofu code under the five-repository DAG ([ADR 0063](0063-five-repositories-form-a-strict-dependency-dag.md)).
- Protect remote OTLP telemetry ingestion with dual authentication and strict payload bounds without exposing Prometheus, Loki, or Tempo.
- Enforce Pod Security `restricted`, single-type kube-router NetworkPolicies, native CEL admission guards, and CIS 2.0 k3s node hardening across every public workload.

## Considered Options

- **Dedicated `ingress-public` and `otel-ingest` namespaces, OpenTofu Cloudflare module, Access Service Tokens for telemetry, and CIS 2.0 k3s baseline**: chosen.
- **Share the existing private Cloudflare Tunnel and `kube-system` Traefik instance for public endpoints**: rejected, because a single tunnel or Access policy error exposes internal administration services and the Kubernetes API.
- **Manage Cloudflare tunnel routes and Access policies manually in the dashboard or through imperative CLI sync**: rejected, because manual edits drift from git and lack plan review.
- **Expose Prometheus remote-write, Loki push, or Tempo directly through Cloudflare**: rejected, because direct backend exposure bypasses payload caps, cardinality filtering, and collector-side bearer authentication.
- **Use mTLS client certificates instead of Cloudflare Access Service Tokens for remote OTLP telemetry**: deferred until remote clients need device-bound X.509 lifecycle management beyond Service Tokens.

## Decision Outcome

Chosen option: "Dedicated `ingress-public` and `otel-ingest` namespaces, OpenTofu Cloudflare module, Access Service Tokens for telemetry, and CIS 2.0 k3s baseline", because it separates blast radius at both Cloudflare and Kubernetes layers using native open tools.

**Isolated public ingress plane.** Public traffic enters through a dedicated `cloudflared-public` tunnel and `traefik-public` controller (`ClusterIP`, `api.dashboard: false`, `forwardedHeaders.trustedIPs`) in namespace `ingress-public` (Pod Security `restricted`). Single-type kube-router NetworkPolicies block `cloudflared-public` from TCP 6443 and private CIDR ranges, and limit `traefik-public` egress to explicitly allowed public targets. Future public services run in dedicated `public-*` namespaces with `ResourceQuota`, `LimitRange`, and `gVisor` sandboxing when handling untrusted payloads.

**Cloudflare as OpenTofu code.** `dan-petty/infra` holds a reusable `cloudflare-public-ingress` OpenTofu module, and `dan-petty/homelab` invokes it from a live `tf/cloudflare/` root. Every public tunnel route pins an exact `hostname` and `path` and ends with `http_status:404`. Edge WAF rules and rate limits drop malformed or unsigned traffic before it crosses the tunnel.

**Three public exposure tiers.**
- **Signed webhooks (Tier A)**: Cloudflare Access Bypass on the exact webhook path with no static IP list, WAF method/header checks, Traefik `rateLimit`, `inFlightReq`, and `buffering` middlewares, and mandatory origin signature verification ([ADR 0009](0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md)).
- **Remote telemetry and machine APIs (Tier B)**: Cloudflare Access Service Tokens (`CF-Access-Client-Id` and `CF-Access-Client-Secret`) at the edge, origin `Cf-Access-Jwt-Assertion` verification, and an isolated `otel-ingest` collector with `bearertokenauth` (External Secrets Operator, [ADR 0033](0033-service-secrets-come-from-external-secrets-operator.md)), `memory_limiter`, and metric/attribute allowlists forwarding only to the internal `otel` collector on TCP 4318.
- **Public human services (Tier C)**: Cloudflare Managed WAF, bot protection, Traefik security headers, and Access IdP enforcement when authenticated.

**K3s node and cluster admission hardening.** `dan-petty/infra` Ansible roles enforce CIS 2.0 API server, controller-manager, scheduler, kubelet (`protectKernelDefaults`, `readOnlyPort: 0`, `podPidsLimit`), kernel sysctl, and expanded Kubernetes API audit-log rules, applied one node at a time in `dan-petty/homelab`. Native CEL `ValidatingAdmissionPolicy` rules refuse `NodePort`/`LoadBalancer`/`externalIPs` services, unguarded `traefik-public` Ingresses, and unpinned image digests.

### Consequences

- Good, because a public route misconfiguration cannot reach `argocd`, `monitoring`, `llm`, `gitea`, `mattermost`, or the Kubernetes API.
- Good, because Cloudflare edge configuration gains git history, plan review, and drift detection.
- Good, because remote telemetry cannot exhaust Prometheus or Loki cardinality or bypass authentication.
- Bad, because operating a second `cloudflared` and Traefik deployment adds two small workloads and one Ingress cutover step for existing webhooks.

### Confirmation

- `kubectl kustomize k8s/devops | kubeconform -strict` and `devops k8s lint k8s/devops` validate the hardened webhook middlewares and Ingress manifests.
- `tests/invariants/test_adr_records.py` and `tests/roadmap/test_roadmap_adr.py` verify this record and its token budget.
- Live verification in `dan-petty/homelab` confirms `ingress-public` cannot dial `argocd`, `monitoring`, `llm`, or TCP 6443, and weekly `kube-bench` (`k3s-cis-2.0`) scores the nodes.

## More Information

- Tracked issues: `#9294`, `#9295`, `dan-petty/infra#497`, `dan-petty/infra#498`, `dan-petty/infra#499`, `dan-petty/homelab#1224`, `dan-petty/homelab#1225`, `dan-petty/homelab#1226`, `dan-petty/homelab#806`, `dan-petty/homelab#340`.
- Service patterns: [docs/SERVICE_PATTERNS.md](../SERVICE_PATTERNS.md#1-ingress-and-webhooks).

## Status History

- 2026-12-10: Accepted by owner decision on isolated public namespaces, OpenTofu Cloudflare management, and Access Service Tokens (#9294).
- 2026-12-19: Amended by ADR 0078, section Decision Outcome.
- 2026-12-20: In-flight limit for each client replaced by time and rate limits on agentgateway (ADR 0079).
