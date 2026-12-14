## ADDED Requirements

### Requirement: The push reads the owners of the keys of a live Secret
The push SHALL read each live Secret with `--show-managed-fields`. So a key that the field manager `devops-cli` owns alone and that the push no longer writes counts as removed. The push then restarts the workloads of the Secret.

#### Scenario: A removed key restarts the workloads
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k no_row_writes` pushes `devops/mcp-server` with a fake cluster that returns `managedFields` only for `--show-managed-fields`, and the live Secret holds a key with no row that `devops-cli` owns alone
- **THEN** the push restarts `deployment/mcp-server`.

#### Scenario: The dry run lists the read with the flag
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k dry_run_makes_no_request_and_prints_the_requests_in_order` lists the requests of a push
- **THEN** the read of each Secret has `--show-managed-fields`.
