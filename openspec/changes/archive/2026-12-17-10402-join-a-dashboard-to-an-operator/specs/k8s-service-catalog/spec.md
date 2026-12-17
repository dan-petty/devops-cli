## ADDED Requirements

### Requirement: A dashboard of an operator workload names its catalog service
The catalog command SHALL join a service table that sets `catalog_service` to the catalog entry of that name, when no rendered workload has the `namespace` and `workload` of the table. It SHALL exit 1 when the name is no entry of `catalog.toml`, when the entry has no workload in the namespace of the table, or when a render holds the workload.

#### Scenario: A workload that an operator makes
- **WHEN** `uv run pytest -n 4 tests/k8s/test_k8s_catalog.py -k operator_workload_joins` runs the catalog on a table with a workload that no render holds and `catalog_service = "worker"`
- **THEN** the command exits 0 and the `worker` row holds the dashboard

#### Scenario: A wrong catalog service
- **WHEN** `uv run pytest -n 4 tests/k8s/test_k8s_catalog.py -k wrong_catalog_service` runs the catalog on a table with no `catalog_service`, an unknown one, one with no workload in the namespace, or one for a rendered workload
- **THEN** each run exits 1
