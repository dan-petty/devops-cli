## ADDED Requirements

### Requirement: The token keys never adopt a live value
The push SHALL NOT adopt the live value of `DEVOPS_CLI_ARGOCD_TOKEN` or `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server` into the keyring. When the keyring entry of such a key is empty and the Secret holds a value, the push SHALL apply the live value unchanged. It SHALL name the empty keyring entry. So the push removes no token and restarts no pod for that key.

#### Scenario: A live admin token is not adopted
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k never_adopt_a_live` pushes `devops/mcp-server` with empty keyring entries for the two tokens, while the live Secret holds values that the push wrote
- **THEN** the push stores nothing in the keyring, applies the 3 live values unchanged, restarts no workload and names keyring `argocd_mcp_token`.

#### Scenario: A kept value is applied byte for byte
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k kept_live_value` pushes `devops/mcp-server` while the live value of `DEVOPS_CLI_ARGOCD_TOKEN` is not UTF-8 text
- **THEN** the push applies the same bytes and restarts no workload.

#### Scenario: The dry run lists no keyring write for the token keys
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k never_adopts` lists the requests of a push of `devops/mcp-server`
- **THEN** the only keyring write is the one of `mcp_token`.

### Requirement: The push tells what happens to a live token value
When the push keeps the live value of a token key of `devops/mcp-server`, the plan SHALL show `would keep`, and the warning SHALL say so. When the live value of such a key differs from the keyring, the stop SHALL NOT offer to adopt the live value. It SHALL name the replace with `--only` and `--rotate`.

#### Scenario: The plan tells what happens to the live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k plan_of_a_token` plans a push of `devops/mcp-server` with an empty keyring entry for `argocd_mcp_token`
- **THEN** the plan shows `would keep` for a live value of any field manager and for an empty live value. It shows `would skip` for no live value, and no restart.

#### Scenario: A differing token key gets advice for a key that never adopts
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key` pushes `devops/mcp-server` while the live values of `DEVOPS_CLI_MCP_TOKEN` and `DEVOPS_CLI_ARGOCD_TOKEN` differ from the keyring
- **THEN** the push stops and gives the caller's advice for `DEVOPS_CLI_MCP_TOKEN`. For `DEVOPS_CLI_ARGOCD_TOKEN`, it names `devops k8s push-secrets --only devops/mcp-server --rotate` and no other Secret. It tells that a delete of the keyring entry keeps the live value.

#### Scenario: The dry run lists a keyring write only for a key that can get a value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k keyring_write_only` lists the requests of a push of a key that adopts, of a key with a generator and no adoption, and of a key with neither
- **THEN** the dry run lists the keyring write of the first 2 keys and not of the third.

#### Scenario: The dry run names the kept live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k live_value_that_a_token_key_keeps` lists the requests of a push of `devops/mcp-server`
- **THEN** the applied Secret names the live value as the source of `DEVOPS_CLI_ARGOCD_TOKEN` when its keyring entry is empty.
