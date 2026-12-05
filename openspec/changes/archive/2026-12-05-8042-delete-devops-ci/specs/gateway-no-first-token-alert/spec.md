## MODIFIED Requirements

### Requirement: Gateway first-token alerts live in rule group `llm-gateway`

`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define rule group `llm-gateway` containing `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow`, each with `severity: warning` and a matching `Do this` row in `k8s/README.md`.

#### Scenario: Promtool and k8s gates accept `llm-gateway`

- **WHEN** running `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and `promtool check rules`
- **THEN** both rules load with zero errors and every alert has a documented `Do this` step
