# Tasks

## 1. Behavior

- [x] 1.1 Remove `devops/roadmap-service-llm-key` from `CLUSTER_SECRETS`, keep `roadmap_key_bootstrap.py` self-contained, and add regression tests
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py tests/k8s/test_roadmap_service_key.py tests/commands/k8s/test_bootstrap_roadmap_key.py`

## 2. Documents

- [x] 2.1 Update the Cluster Secrets section of `k8s/README.md` to name External Secrets as the owner of `devops/roadmap-service-llm-key` key `api-key`
  - Verification: `$ uv run devops docs check`
