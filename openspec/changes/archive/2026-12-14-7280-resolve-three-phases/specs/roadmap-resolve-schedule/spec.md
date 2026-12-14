## ADDED Requirements

### Requirement: Resolve agent container holds only DEVOPS_CLI_AI_API_KEY
The `agent` initContainer of `WorkflowTemplate/roadmap-resolve` SHALL hold only `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (key `api-key`), with no GitHub credential, no Valkey password, and no `state` volume mount.

#### Scenario: Agent container holds only the model key
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` runs
- **THEN** the template validates with `prepare` and `agent` in `initContainers` and `publish` in `container`
