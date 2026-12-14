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
When the push leaves out a token key of `devops/mcp-server` and removes its live value, the plan SHALL show `would remove`, and the warning SHALL say so. When the live value of such a key differs from the keyring, the stop SHALL NOT advise a delete of the keyring entry. It SHALL name the replace with `--only` and `--rotate`.

#### Scenario: The plan tells what happens to the live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k "never_adopt_a_live or plan_of_a_token"` plans a push of `devops/mcp-server` with an empty keyring entry for `argocd_mcp_token`
- **THEN** the plan shows `would remove` and the restart for a live value that `devops-cli` owns alone. It shows `would skip` and no restart for a live value of another field manager, and for no live value.

#### Scenario: A differing token key gets no advice to delete its keyring entry
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key` pushes `devops/mcp-server` while the live values of `DEVOPS_CLI_MCP_TOKEN` and `DEVOPS_CLI_ARGOCD_TOKEN` differ from the keyring
- **THEN** the push stops and gives the caller's advice for `DEVOPS_CLI_MCP_TOKEN`. For `DEVOPS_CLI_ARGOCD_TOKEN`, it names only `devops k8s push-secrets --only devops/mcp-server --rotate`.

#### Scenario: The dry run lists a keyring write only for a key that can get a value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k keyring_write_only` lists the requests of a push of a key that adopts, of a key with a generator and no adoption, and of a key with neither
- **THEN** the dry run lists the keyring write of the first 2 keys and not of the third.
