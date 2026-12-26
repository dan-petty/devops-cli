# Tasks

## 1. The tables

Kind: behavior. Changes: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `tests/commands/k8s/test_k8s.py`.

- [x] 1.1 Add the two paths. The dry run lists `llm/tei-embedding.yaml` under `manifests` and `llm/tei-reranker.yaml` under `post_helm`.
  - Verification: `$ uv run devops k8s deploy-stack --stack llm --k8s-dir <environment checkout>/k8s --dry-run`

## 2. The documents

Kind: docs. Changes: `docs/adr/0073-retrieval-stack.md`, `k8s/README.md`.

- [x] 2.1 Add the status line of ADR 0073 and remove the row of the retired Secret.
  - Verification: `$ ! git grep -n valkey-runs-auth -- k8s`
