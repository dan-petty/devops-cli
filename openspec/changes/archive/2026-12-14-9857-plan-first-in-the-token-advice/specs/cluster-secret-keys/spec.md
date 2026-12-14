## MODIFIED Requirements

### Requirement: The push reads the owners of the keys of a live Secret
The push SHALL read each live Secret with `--show-managed-fields`. So a key that the field manager `devops-cli` owns alone and that the push no longer writes counts as removed, and the push then restarts the workloads of the Secret. A key that another manager also owns stays, and no workload restarts for it.

#### Scenario: A removed key restarts the workloads
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k no_row_writes` pushes `devops/mcp-server`. The live Secret holds a key with no row that `devops-cli` owns alone. The fake cluster returns `managedFields` only for `--show-managed-fields`
- **THEN** the push restarts `deployment/mcp-server`.

#### Scenario: A key that another manager also owns stays
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k another_manager_also_owns` plans and pushes `devops/mcp-server`. The live Secret holds a key with no row that `devops-cli` and another manager both own
- **THEN** neither the plan nor the push lists the key as removed, and no workload restarts.

#### Scenario: The dry run lists the read with the flag
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k dry_run_makes_no_request_and_prints_the_requests_in_order` lists the requests of a push
- **THEN** the read of each Secret has `--show-managed-fields`.
