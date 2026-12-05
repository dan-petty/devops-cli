## MODIFIED Requirements

### Requirement: Qdrant Secret scoped to the ingest pods
The stack SHALL reference the Qdrant credential Secret from the ingest WorkflowTemplate only.

#### Scenario: Secret references of the stack
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops`
- **THEN** only the ingest WorkflowTemplate names the Qdrant Secret and both checks exit 0

### Requirement: Network policy selects only the ingest pods
The stack MUST select only the ingest pods for traffic to Qdrant on port 6333, on egress from the ingest pods and on ingress to Qdrant.

#### Scenario: Pod selectors of the Qdrant rules
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get networkpolicy -o yaml` inspects Qdrant rules
- **THEN** both Qdrant egress and ingress rules select only the ingest pods and TCP port 6333

### Requirement: One embedding request at a time
The ingest template MUST set `ai.gateway_concurrency.embedding` to 1.

#### Scenario: Embedding concurrency of the template
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get workflowtemplate rag-ingest -o yaml` runs
- **THEN** the template configures `ai.gateway_concurrency.embedding` at 1

### Requirement: Lag alert
The stack MUST ship a `RagIngestBehind` alert on the ingest freshness metric.

#### Scenario: Alert rule present
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml` and `promtool test rules` runs `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`
- **THEN** `RagIngestBehind` validates and fires after two schedule periods without a success

### Requirement: Stack command renders the resources
`devops k8s deploy-stack --stack all` MUST render the ingest WorkflowTemplate and the CronWorkflow.

#### Scenario: Rendered stack
- **WHEN** `uv run devops k8s deploy-stack --stack all --dry-run` renders the devops stack
- **THEN** the rendered plan includes the ingest WorkflowTemplate and CronWorkflow in namespace `devops`
