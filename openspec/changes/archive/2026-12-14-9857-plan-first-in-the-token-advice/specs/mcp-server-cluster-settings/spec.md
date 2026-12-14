## MODIFIED Requirements

### Requirement: The push tells what happens to a live token value
When the push keeps the live value of a token key of `devops/mcp-server`, the plan SHALL show `would keep`, and the warning SHALL say so. When the live value of such a key differs from the keyring, the stop SHALL NOT offer to adopt the live value. It SHALL name a plan of the replace with `--only`, `--context`, `--rotate` and `--plan`. A replace also rotates the other differing keys of the Secret.

#### Scenario: The plan tells what happens to the live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k plan_of_a_token` plans a push of `devops/mcp-server` with an empty keyring entry for `argocd_mcp_token`
- **THEN** the plan shows `would keep` for a live value of any field manager and for an empty live value. It shows `would skip` for no live value, and no restart.

#### Scenario: A differing token key gets advice for a key that never adopts
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key` pushes `devops/mcp-server`. The live values of its 3 token keys differ from the keyring
- **THEN** the push stops and gives the caller's advice for `DEVOPS_CLI_MCP_TOKEN`. For the Argo CD and Grafana tokens, it names `devops k8s push-secrets --only devops/mcp-server --context test-ctx --rotate --plan` one time. It tells that a delete of the keyring entry keeps the live value.

#### Scenario: The dry run lists a keyring write only for a key that can get a value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k keyring_write_only` lists the requests of a push. The push has 3 keys: one that adopts, one with a generator and no adoption, and one with neither
- **THEN** the dry run lists the keyring write of the first 2 keys and not of the third.

#### Scenario: The dry run names the kept live value
- **WHEN** `uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k live_value_that_a_token_key_keeps` lists the requests of a push of `devops/mcp-server`
- **THEN** the applied Secret names the live value as the source of `DEVOPS_CLI_ARGOCD_TOKEN` when its keyring entry is empty.
