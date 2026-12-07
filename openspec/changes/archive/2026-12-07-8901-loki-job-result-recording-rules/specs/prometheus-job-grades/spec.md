## ADDED Requirements

### Requirement: Loki 1-minute recording rules for roadmap job result lines
`k8s/devops/monitoring/loki-rules-values.yaml` SHALL define ConfigMap `loki-rules-devops-cli` (`devops-cli.yaml`) under `extraObjects.loki-rules-devops-cli` containing one 1-minute Loki recording rule group emitting `devops_cli:job_attempts:count1m`, `devops_cli:job_tokens:sum1m`, `devops_cli:job_seconds:sum1m`, `devops_cli:job_cost_usd_micros:sum1m`, `devops_cli:job_model_calls:sum1m`, and `devops_cli:job_gh_requests:sum1m` keyed by `roadmap_job`, `repo`, `infra`, `success`, and `first_pass`.

#### Scenario: Helm renders the Loki recording rules ConfigMap in Monolithic mode
- **WHEN** `helm template` renders chart `grafana-community/loki` `21.6.6` with `infra/helm/loki/values.yaml` (`deploymentMode: Monolithic`) and `k8s/devops/monitoring/loki-rules-values.yaml`
- **THEN** `helm template` exits 0 and renders ConfigMap `loki-rules-devops-cli` containing `devops-cli.yaml` with the six recording rules and `uv run devops docs check` passes
