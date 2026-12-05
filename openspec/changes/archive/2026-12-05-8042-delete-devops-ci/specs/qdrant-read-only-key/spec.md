## MODIFIED Requirements

### Requirement: The runner holds no write path
The runner pod SHALL hold no Qdrant key (#6518). A pod that loads Secret `devops/devops-cli` with `envFrom` and sets no `DEVOPS_CLI_QDRANT_API_KEY` of its own, such as a Job of CronJob `devops-cli`, SHALL get its Qdrant key from the read-only key, and no row of Secret `devops/devops-cli` SHALL name the admin key `api-key`.

#### Scenario: The runner template holds no Qdrant key
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders CronJob `devops-cli-runner`
- **THEN** its container has no `envFrom` and no `DEVOPS_CLI_QDRANT_API_KEY`

#### Scenario: The Secret holds only the read-only key
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs, and a person runs `uv run devops k8s push-secrets --stack devops --dry-run`
- **THEN** the check passes only when WorkflowTemplate `rag-ingest` is the one object of `k8s/devops` that names the Secret of the admin key
- **AND** the dry run writes `DEVOPS_CLI_QDRANT_API_KEY` of Secret `devops/devops-cli` from keyring `qdrant_read_only_api_key`, and from no other keyring entry
