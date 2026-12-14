## ADDED Requirements

### Requirement: The token keys never adopt a live value
The push SHALL NOT adopt the live value of `DEVOPS_CLI_ARGOCD_TOKEN` or `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server` into the keyring. When the keyring entry of such a key is empty, the push SHALL leave the key out of the apply and SHALL name the empty keyring entry. So server-side apply removes a value that an earlier push wrote, and the push restarts `deployment/mcp-server`.

#### Scenario: A live admin token is not adopted
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k never_adopt_a_live` pushes `devops/mcp-server` with empty keyring entries for the two tokens, while the live Secret holds values that the push wrote
- **THEN** the push stores nothing in the keyring, applies only `DEVOPS_CLI_MCP_TOKEN`, restarts `deployment/mcp-server` and names keyring `argocd_mcp_token`.

#### Scenario: The dry run lists no keyring write for the token keys
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k never_adopts` lists the requests of a push of `devops/mcp-server`
- **THEN** the only keyring write is the one of `mcp_token`.
