## MODIFIED Requirements

### Requirement: Argo CD and Grafana settings
The `mcp-server` Deployment SHALL read Argo CD and Grafana URL settings from the stack ConfigMap and bearer tokens from the Secret that `devops k8s push-secrets` writes, without an ExternalSecret. The push SHALL take the Argo CD token from the credential `argocd.mcp_token`, the token of the Argo CD account `mcp-server`, and never from `argocd.token`.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the Deployment manifest and secret generator table.
- **THEN** The check exits 0.

#### Scenario: The Argo CD token source
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py -k secrets_and_manifest` reads the table of Secret `devops/mcp-server`
- **THEN** key `DEVOPS_CLI_ARGOCD_TOKEN` reads keyring `argocd_mcp_token` and is optional.

#### Scenario: The live tool reads Argo CD
- **WHEN** an agent runs `devops k8s mcp-server-check` after Argo CD synced dan-petty/homelab PR #1433 (merge commit `42101837`) and the token is pushed, and sends one list request with the token: `printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli argocd_mcp_token)" | curl -s -H @- "$(uv run devops config get argocd.url)/api/v1/applications" | jq '[.items[]?.metadata.name] | index("argocd") != null'`
- **THEN** the row `argo_cd_applications_list` is ok, the check exits 0, and the list request prints `true`. The check prints only the first line of a row, and Argo CD answers HTTP 200 with no items when RBAC filters each Application, so the list request gives the proof.

#### Scenario: The token cannot sync
- **WHEN** an agent sends one sync request for Application `devops` with the token of the account `mcp-server`
- **THEN** Argo CD answers HTTP 403.

## ADDED Requirements

### Requirement: Grafana token source
The push SHALL take the Grafana token of Secret `devops/mcp-server` from the credential `grafana.mcp_token`, the token of a Grafana service account with role Viewer, and never from `grafana.token`, the token of the Admin service account `devops-cli`.

#### Scenario: The Grafana token source
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py -k secrets_and_manifest` reads the table of Secret `devops/mcp-server`
- **THEN** key `DEVOPS_CLI_GRAFANA_TOKEN` reads keyring `grafana_mcp_token` and is optional.
