# Spec Delta

## MODIFIED Requirements

### Requirement: Split WorkflowTemplate isolates credentials and sets plan args
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, ADR 0022 labels, args `["roadmap", "split", "--plan", "--limit", "2", "--skip-if-paused"]`, `DEVOPS_CLI_ROADMAP_STATE_USER: agent`, and the secret keys `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `agent` of Secret `valkey-roadmap-auth`.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`
- **THEN** the labels, token settings, the state user, the secret keys, and the plan args with `--skip-if-paused` match
