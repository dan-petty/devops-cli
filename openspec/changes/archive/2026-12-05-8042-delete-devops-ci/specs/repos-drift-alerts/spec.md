## MODIFIED Requirements

### Requirement: The pod of the drift check holds only the App key
The pod of CronJob `repos-drift` SHALL take only the key `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` of Secret `devops-cli`, SHALL set `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK` to `true` and `OTEL_SERVICE_NAME` to `repos-drift`, SHALL mount no ServiceAccount token, and SHALL meet Pod Security `restricted`.

#### Scenario: The pod spec
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops/`
- **THEN** the pod of CronJob `repos-drift` reads one key of Secret `devops-cli`, sets the two variables, has `automountServiceAccountToken: false`, and passes the Pod Security check
