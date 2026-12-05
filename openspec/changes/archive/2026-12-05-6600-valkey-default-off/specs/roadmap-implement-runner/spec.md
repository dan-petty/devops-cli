## MODIFIED Requirements

### Requirement: The policy pins the secrets, the volumes and the host of a Job of the Service
The policy SHALL refuse a Job unless each `env` entry with `valueFrom` reads `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`, `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD` or `VALKEY_AGENT_PASSWORD` of Secret `devops-cli` through `secretKeyRef` in the variable of its name or mapping those three Valkey keys into `DEVOPS_CLI_VALKEY_PASSWORD`, on the three containers the model key only in `agent` and the App key and the password of the cache only elsewhere, the volumes are those of the template, and the pod sets no `hostNetwork`, `hostPID` or `hostIPC`.

#### Scenario: A Job with another source or volume
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` changes the Job from the template in one way: an `env` with `valueFrom` from another Secret, an unlisted key of Secret `devops-cli` such as `DEVOPS_CLI_QDRANT_API_KEY` or `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN`, maps a key to another variable name outside the allowed Valkey role keys, gives the App key or cache password to `agent`, gives the model key to `prepare` or `publish`, adds a `hostPath` volume, a Secret volume, a ConfigMap volume of another name, `hostNetwork`, `hostPID` or `hostIPC`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The keys of the template
- **WHEN** a person creates the Job from the template as the Service with `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server`
- **THEN** the policy admits the Job with `VALKEY_SWEEP_PASSWORD` mapped to `DEVOPS_CLI_VALKEY_PASSWORD` and `DEVOPS_CLI_VALKEY_USER=sweep` in each container `secretKeyRef` / `env`
