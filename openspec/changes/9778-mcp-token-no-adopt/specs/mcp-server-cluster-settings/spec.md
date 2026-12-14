## ADDED Requirements

### Requirement: The token keys never adopt a live value
The push SHALL NOT adopt the live value of `DEVOPS_CLI_ARGOCD_TOKEN` or `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server` into the keyring. When the keyring entry of such a key is empty, the push SHALL leave the key out of the apply and SHALL name the empty keyring entry. So server-side apply removes a value that an earlier push wrote, and the push restarts `deployment/mcp-server`.

#### Scenario: A live admin token is not adopted
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k never_adopt_a_live` pushes `devops/mcp-server` with empty keyring entries for the two tokens, while the live Secret holds values that the push wrote
- **THEN** the push stores nothing in the keyring, applies only `DEVOPS_CLI_MCP_TOKEN`, restarts `deployment/mcp-server` and names keyring `argocd_mcp_token`.

#### Scenario: The dry run lists no keyring write for the token keys
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k never_adopts` lists the requests of a push of `devops/mcp-server`
- **THEN** the only keyring write is the one of `mcp_token`.

### Requirement: The push tells what happens to a live token value
The skip warning of a token key of `devops/mcp-server` SHALL say whether the push removes the live value. When the live value of such a key differs from the keyring, the stop SHALL give only the replace with `devops k8s push-secrets --rotate` and SHALL NOT advise a delete of the keyring entry.

#### Scenario: The skip warning tells what happens to the live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k "never_adopt_a_live or skip_warning_of_a_token"` plans a push of `devops/mcp-server` with an empty keyring entry for `argocd_mcp_token`
- **THEN** the warning says that the push removes a live value that it owns alone, says that a live value of another field manager stays, and names only the empty entry when the key has no live value.

#### Scenario: A differing token key gets no advice to delete its keyring entry
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key` pushes `devops/mcp-server` while the live values of `DEVOPS_CLI_MCP_TOKEN` and `DEVOPS_CLI_ARGOCD_TOKEN` differ from the keyring
- **THEN** the push stops, gives the caller's advice for `DEVOPS_CLI_MCP_TOKEN`, and gives only the replace with `devops k8s push-secrets --rotate` for `DEVOPS_CLI_ARGOCD_TOKEN`.
