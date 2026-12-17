## ADDED Requirements

### Requirement: A table of another repository reads a Sloth spec of the product
The package of devops-cli SHALL ship the Sloth specs of `k8s/devops/monitoring/slos`. A relative `sloth_spec` under that folder that neither the folder of the spec file nor the current folder holds SHALL read the spec that the running release ships.

#### Scenario: A table of an infra repository
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k sloth_spec_of_the_product` loads a table with `sloth_spec = "k8s/devops/monitoring/slos/llm-gateway-requests.yaml"` from a folder that holds no such file
- **THEN** the spec has the objective of the shipped Sloth spec

#### Scenario: A path that no folder holds
- **WHEN** `sloth_spec` names a file that the running release does not ship, or a file outside `k8s/devops/monitoring/slos`, and no folder holds it
- **THEN** validation fails with `sloth_spec file not found`
