## MODIFIED Requirements

### Requirement: Split WorkflowTemplate isolates credentials and sets plan args
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, pod label `valkey-client: "true"` and ADR 0022 labels, args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]`, `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli` (`key: VALKEY_SWEEP_PASSWORD`), and `DEVOPS_CLI_ROADMAP_STATE_USER: sweep` with key `sweep` of Secret `valkey-roadmap-auth`.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`, and `uv run devops k8s lint k8s/devops` runs
- **THEN** the token settings, state user, secret keys (including `VALKEY_SWEEP_PASSWORD`), and args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]` match without `--plan`, and the lint exits 0

#### Scenario: The pod labels hold the store label
- **WHEN** the same test reads `spec.podMetadata.labels`
- **THEN** the labels are `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-split`, `app.kubernetes.io/part-of: devops-cli-stack`, `app.kubernetes.io/managed-by: roadmap-service` and `valkey-client: "true"`
