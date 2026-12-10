# Tasks

## 1. Manifests

- [x] 1.1 Add `roadmap-service-in-flight` (`inFlightReq`) and `roadmap-service-body-limit` (`buffering`) middlewares to `k8s/devops/roadmap-service/middleware.yaml` and attach them in `k8s/devops/roadmap-service/ingress.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 Write ADR 0064 (`docs/adr/0064-public-ingress-uses-an-isolated-cloudflare-plane.md`), update `docs/SERVICE_PATTERNS.md` (`IN8`) and `docs/CLUSTER.md`, regenerate `docs/adr/README.md`, and update the ADR token-headroom comment in `src/devops_cli/config/constants.py`
  - Verification: `$ uv run devops docs check && uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`

## Workflow follow-up

- Implement reusable Cloudflare OpenTofu module, public k8s bases, and k3s CIS 2.0 Ansible hardening in `dan-petty/infra#497`, `dan-petty/infra#498`, and `dan-petty/infra#499`.
- Deploy `tf/cloudflare/`, `ingress-public`, `otel-ingest`, admission guards, and CIS 2.0 node rollout in `dan-petty/homelab#1224`, `dan-petty/homelab#1225`, and `dan-petty/homelab#1226`.
- Cut `roadmap-service` Ingress and NetworkPolicy over to `traefik-public` in `#9295` once `dan-petty/homelab#1225` is live.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
