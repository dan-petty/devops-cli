# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for owner installation ID resolution, fail-closed errors, grant checks, and webhook refusal
  - Verification: `$ uv run pytest tests/github/test_owner_installation_ids.py -q`
- [x] 1.2 Implement `service.github_app.installation_ids` config validation, scoped owner lookup, isolated token/session/ledger keying, multi-owner grant checks, and webhook installation checks
  - Verification: `$ uv run pytest tests/github/test_owner_installation_ids.py tests/github/test_github_app_identity.py tests/github/test_service_app_grant.py tests/server/test_server_service.py -q`

## 2. Documents

- [x] 2.1 Update Kubernetes ConfigMaps, `docs/CLUSTER.md`, ADR 0015 status history, and regenerate docs
  - Verification: `$ uv run devops docs generate && uv run pytest tests/k8s/test_k8s_configmap.py tests/docs/ -q`
