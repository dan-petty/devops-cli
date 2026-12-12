# Spec Delta

## MODIFIED Requirements

### Requirement: Split WorkflowTemplate isolates credentials and sets plan args
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, the pod label `valkey-client: "true"` and the ADR 0022 labels, the args `["roadmap", "split", "--plan", "--limit", "2", "--skip-if-paused"]`, and `DEVOPS_CLI_ROADMAP_STATE_USER: agent` with its password from key `agent` of Secret `valkey-roadmap-auth`.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`
- **THEN** the token settings, the state user, the secret keys `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and the key `agent` of `valkey-roadmap-auth`, and the plan args with `--skip-if-paused` match

#### Scenario: The pod labels hold the store label
- **WHEN** the same test reads `spec.podMetadata.labels`
- **THEN** the labels are `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-split`, `app.kubernetes.io/part-of: devops-cli-stack`, `app.kubernetes.io/managed-by: roadmap-service` and `valkey-client: "true"`
