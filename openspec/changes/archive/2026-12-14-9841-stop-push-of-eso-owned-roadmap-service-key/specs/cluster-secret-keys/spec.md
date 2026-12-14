## ADDED Requirements

### Requirement: Product table omits the ESO-owned roadmap Service key
`CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py` SHALL hold no row for Secret `devops/roadmap-service-llm-key`, and `devops k8s push-secrets --plan` for the `devops` stack MUST NOT stop on that Secret when External Secrets owns key `api-key`.

#### Scenario: Plan skips the ESO-owned key
- **WHEN** `devops k8s push-secrets --stack devops --plan` runs with a live `devops/roadmap-service-llm-key` Secret whose `f:api-key` field manager is `externalsecrets.external-secrets.io/roadmap-service-llm-key`
- **THEN** the command exits 0 with no entry for `devops/roadmap-service-llm-key` and no `Live values differ from the keyring` stop
