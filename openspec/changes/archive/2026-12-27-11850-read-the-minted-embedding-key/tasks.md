# Tasks

## 1. The table of the push

Kind: behavior. Changes: `src/devops_cli/k8s/cluster_secrets.py`, `tests/k8s/test_cluster_secrets.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/invariants/test_k8s_manifests.py`, `tests/commands/k8s/test_k8s.py`.

- [x] 1.1 Add `test_the_plan_of_brain_mcp_names_three_keys_and_the_old_embedding_key_as_removed`, and change the tests that name 4 keys. They fail with the old table.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_cluster_secrets.py tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py`
- [x] 1.2 Remove the entry `DEVOPS_CLI_AI_API_KEY` of `devops/brain-mcp` and the constant `BRAIN_MCP_EMBEDDING_KEY`.
  - Verification: `$ ! git grep -n BRAIN_MCP_EMBEDDING_KEY -- src tests`

## 2. The Deployment

Kind: manifests. Changes: `k8s/devops/brain-mcp/deployment.yaml`.

- [x] 2.1 Read the key from Secret `brain-mcp-llm-key`, key `api-key`, optional.
  - Verification: `$ uv run devops k8s validate k8s/devops/brain-mcp`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. The documents

Kind: other. Changes: `k8s/README.md`, `SECURITY.md`, `docs/CLUSTER.md`.

- [x] 3.1 Name the minted Secret, its reader, its limit, the restart, and what a push does with an old value.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds the change and the sync of dan-petty/homelab#2430, check that Secret `devops/brain-mcp-llm-key` has the key `api-key` (names only) and that the pod of `brain-mcp` is newer than the Secret. If the pod is older, run `kubectl -n devops rollout restart deployment/brain-mcp`. Then send one search to the endpoint with `devops brain search`, and post in one comment on #11850 that the answer has records of the source `docs` and that the outcome is `ok`.
