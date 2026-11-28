# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for Longhorn-only, mixed-pod, single CNPG, and non-eviction drain-check outputs
  - Verification: `$ uv run devops ci test tests/infra/test_nodes.py tests/commands/test_infra_node.py tests/commands/test_infra_apply.py`
- [x] 1.2 Parse every eviction error line in `Cluster.drain_check` (`src/devops_cli/infra/nodes.py`)
  - Verification: `$ uv run devops ci test tests/infra/test_nodes.py tests/commands/test_infra_node.py tests/commands/test_infra_apply.py`

## 2. Documents

- [x] 2.1 Update `infra-node` OpenSpec requirements for Longhorn instance-manager dry-run filtering
  - Verification: `$ uv run devops openspec check`
