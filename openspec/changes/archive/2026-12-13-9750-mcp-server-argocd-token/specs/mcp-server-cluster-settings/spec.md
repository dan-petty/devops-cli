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
- **WHEN** an agent runs `devops k8s mcp-server-check` after dan-petty/homelab#1431 is synced and the token is pushed
- **THEN** the row `argo_cd_applications_list` is ok and the check exits 0.
