## MODIFIED Requirements

### Requirement: The pods that read the brain send the cache password
The WorkflowTemplates `roadmap-sweep` and `roadmap-metrics` SHALL set `DEVOPS_CLI_VALKEY_PASSWORD` from key `VALKEY_SWEEP_PASSWORD` of Secret `devops-cli` with `optional: true`, so the pods whose `job` matches the selector of the alert `BrainValkeyFallback` send the password of `valkey.username` to valkey-devops.

#### Scenario: The sweep template holds the cache password
- **WHEN** a person runs `uv run devops k8s lint k8s/devops`, and after the release `kubectl -n devops get workflowtemplate roadmap-sweep -o jsonpath='{.spec.templates[*].container.env[?(@.name=="DEVOPS_CLI_VALKEY_PASSWORD")].name}'`
- **THEN** the lint passes and the command prints the name one time

#### Scenario: The metrics template holds the cache password
- **WHEN** a person runs `uv run devops k8s lint k8s/devops`, and after the release `kubectl -n devops get workflowtemplate roadmap-metrics -o jsonpath='{.spec.templates[*].container.env[?(@.name=="DEVOPS_CLI_VALKEY_PASSWORD")].name}'`
- **THEN** the lint passes and the command prints the name one time

#### Scenario: A sweep pod sends no unauthenticated cache command
- **WHEN** a person runs `uv run devops prometheus query 'devops_cli_valkey_cache_errors_total{job=~"roadmap-sweep.*",error="auth"}'` and `uv run devops prometheus query 'sum by (result) (increase(devops_cli_brain_reads_total{job=~"roadmap-sweep.*",store="issue"}[1h]))'` after one sweep of a repository
- **THEN** the first query returns no series, and the second returns no series with `result="fallback"`
