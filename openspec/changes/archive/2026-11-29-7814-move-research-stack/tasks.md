# Tasks

## 1. Behavior

- [x] 1.1 Update tests first for `research` stack ordering, `research/*` secret handoff, and namespace `research` in `searxng-check` and `crawl4ai-check`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s_searxng_check.py tests/commands/k8s/test_k8s_crawl4ai_check.py tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py`
- [x] 1.2 Implement `CONST_K8S_STACKS`, `stack_lifecycle.py`, `cluster_secrets.py`, `searxng_check.py`, `crawl4ai_check.py`, and config/help updates for namespace `research`
  - Verification: `$ uv run pytest -q tests/k8s/ tests/commands/k8s/ tests/invariants/ tests/prometheus/ tests/docs/ tests/ai/mcp/`

## 2. Manifests and Deletion

- [x] 2.1 Remove `k8s/devops/searxng/`, `k8s/devops/crawl4ai/`, `.github/workflows/third-party-image-scan.yml`, and `tests/gate/k8s_checks/searxng_render.py`, add `k8s/devops/networkpolicy-research.yaml`, and update remaining `k8s/devops/` manifests and alerts
  - Verification: `$ uv run devops ci --check --only k8s,kube-linter,actionlint,zizmor`

## 3. Documents

- [x] 3.1 Update `k8s/README.md`, `docs/CLUSTER.md`, and `docs/SDLC.md`, regenerate CLI/MCP docs (`uv run devops docs generate`) and MCP snapshots, and validate documentation checks
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
