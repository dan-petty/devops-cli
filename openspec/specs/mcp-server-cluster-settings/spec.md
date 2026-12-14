# mcp-server-cluster-settings Specification

## Purpose

Defines dedicated read-only Kubernetes RBAC, network egress, Argo CD and Grafana ConfigMap and Push-Secrets credential wiring for Deployment `mcp-server`, plus the `devops k8s mcp-server-check` verification command.

## Requirements

### Requirement: Dedicated service account
The `mcp-server` Deployment SHALL use a dedicated ServiceAccount in namespace `devops` with `automountServiceAccountToken: true`.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the Deployment and ServiceAccount manifests.
- **THEN** The check exits 0.

### Requirement: Read-only cluster role
The ClusterRole `mcp-server` of the `mcp-server` ServiceAccount SHALL grant only `get`, `list` and `watch` on `nodes` and `pods`. RoleBinding `mcp-server-pod-logs` SHALL grant `get` on `pods/log` through ClusterRole `mcp-server-pod-logs` in namespace `devops` only.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the ClusterRole, ClusterRoleBinding and RoleBinding manifests.
- **THEN** The check exits 0.

#### Scenario: Pod logs of namespace devops only
- **WHEN** an agent runs `kubectl auth can-i get pods --subresource=log --as=system:serviceaccount:devops:mcp-server -n devops`, and the same command with `-n kube-system`, after the Argo CD sync of the release
- **THEN** the first command prints `yes` and the second prints `no`.

### Requirement: API server egress
The NetworkPolicy of `mcp-server` SHALL allow TCP 6443 egress to the Kubernetes API server.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the `mcp-server` NetworkPolicy manifest.
- **THEN** The check exits 0.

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

### Requirement: Grafana token source
The push SHALL take the Grafana token of Secret `devops/mcp-server` from the credential `grafana.mcp_token`, the token of a Grafana service account with role Viewer, and never from `grafana.token`, the token of the Admin service account `devops-cli`.

#### Scenario: The Grafana token source
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py -k secrets_and_manifest` reads the table of Secret `devops/mcp-server`
- **THEN** key `DEVOPS_CLI_GRAFANA_TOKEN` reads keyring `grafana_mcp_token` and is optional.

### Requirement: Cluster tool probe
The command `devops k8s mcp-server-check` SHALL call `k8s_status`, `k8s_pods`, `argo_cd_applications_list`, `grafana_dashboards_list` and `prometheus_query` (with `expr` `vector(1)`), exit non-zero when one returns a settings error, and exit 0 when all five return data, the service account cannot delete pods and the service account can get `pods/log`.

#### Scenario: Settings error
- **WHEN** `grafana_dashboards_list` returns a settings error and the other four tools return data.
- **THEN** The check exits non-zero and prints the tool name and the error text.

#### Scenario: All tools return data
- **WHEN** All five tools return data, deleting pods is denied and getting `pods/log` is allowed.
- **THEN** The check exits 0 and prints one line for each tool.

#### Scenario: Delete allowed
- **WHEN** An authorization client reports `delete` on `pods` is allowed for the `mcp-server` ServiceAccount in namespace `devops`.
- **THEN** The check exits non-zero and prints `delete` and `pods`.

#### Scenario: Pod logs denied
- **WHEN** An authorization client reports `get` on `pods/log` is denied for the `mcp-server` ServiceAccount in namespace `devops`.
- **THEN** The check exits non-zero and prints `get` and `pods/log`.

#### Scenario: Forbidden read
- **WHEN** A tool returns `Forbidden: cannot list resource "nodes"`.
- **THEN** The check exits non-zero and prints `list` and `nodes`.

### Requirement: An unavailable MCP server warns
Alert `McpServerUnavailable` SHALL warn when Deployment `devops/mcp-server` wants a replica and has had no available replica for 10 minutes. A Deployment set to 0 replicas MUST NOT fire it.

#### Scenario: No available replica for 10 minutes
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool unit test of the group `mcp-server`, with 1 spec replica and 0 available replicas for 10 minutes
- **THEN** the test passes: the alert fires with the severity `warning`

#### Scenario: Set to zero replicas
- **WHEN** a person sets the Deployment to 0 replicas
- **THEN** the promtool rule test shows no alert

### Requirement: Cluster tool egress ports
The egress NetworkPolicy of `mcp-server` SHALL name the container ports of the cluster tools: TCP 8080 in namespace `argocd`, and TCP 3000 and 9090 in namespace `monitoring`.

#### Scenario: Argo CD answers through its Service
- **WHEN** an agent runs `kubectl exec mcp-egress-probe -n devops -- curl -sS -o /dev/null -w '%{http_code}' http://argocd-server.argocd.svc/healthz` in a throwaway pod that only a copy of the egress policy selects
- **THEN** the command prints `200`.

### Requirement: Prometheus setting
The `mcp-server` Deployment SHALL set `DEVOPS_CLI_PROMETHEUS_URL` to Service `prometheus-server` in namespace `monitoring` on TCP 9090.

#### Scenario: Live probe
- **WHEN** `devops k8s mcp-server-check` runs after the release and the ingress of `monitoring` admits `devops/mcp-server`
- **THEN** the row `prometheus_query` is ok.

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
