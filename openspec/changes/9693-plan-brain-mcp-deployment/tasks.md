# Tasks

## 1. The brain role and its tools (behavior)

Kind: behavior. Reads: `src/devops_cli/ai/mcp/roles.py`, `src/devops_cli/ai/mcp/remote.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/config/constants.py` (exposure table).
Changes: the same files, `src/devops_cli/commands/mcp.py`, `src/devops_cli/lang/en/help.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/ai/mcp/test_mcp_serve.py`.

- [ ] 1.1 Read how `serve_remote` mounts a role and how FastMCP sets a stateless endpoint. If a stateless brain endpoint cannot be mounted, stop and return the item with the evidence.
  - Verification: `$ rg -n "stateless|_ENDPOINT_PATH|def serve_remote" src/devops_cli/ai/mcp/remote.py`
- [ ] 1.2 Add the failing tests: `tools_for_role("brain", ...)` gives the 7 names; a tool with no `proposal_write` flag that is not a brain read is refused; `JOB_ROLES` and their tools do not change; `ops` is refused over the network; `--role brain` mounts only `/brain/mcp`.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_serve.py -k brain`
- [ ] 1.3 Add `ROLE_BRAIN`, `BRAIN_TOOLS`, the flag, the `--role` option and the help text.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp tests/ai/mcp/test_mcp_serve.py`

## 2. Token and caller (behavior)

Kind: behavior. Reads: `src/devops_cli/config/env.py` (`CREDENTIALS`), `src/devops_cli/config/settings.py`, `src/devops_cli/ai/mcp/remote.py`.
Changes: the same files, `tests/security/test_config_declarations.py`, `tests/ai/mcp/test_mcp_serve.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

- [ ] 2.1 Add the failing tests: a request with `roadmap.brain.token` passes as `ws-1`; `mcp.token` gets 401; no token gets 401; a token under 32 characters stops the start; a brain write has origin class `workstation` and client `ws-1`; a tool argument cannot change the client.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py -k "brain and (token or caller)"`
- [ ] 2.2 Add the credential, the `client_id` argument and the brain token read. Declare the variable in `tests/security/test_config_declarations.py`. Regenerate the docs.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_serve.py tests/security/test_config_declarations.py && uv run devops docs check`

## 3. Contract and logs (behavior)

Kind: behavior. Changes: `src/devops_cli/ai/mcp/remote.py` (middleware), `tests/ai/mcp/test_mcp_serve.py`.

- [ ] 3.1 Add the failing tests: each answer holds `contract` and `max_schema`; the current and the previous contract pass; an older contract gets the upgrade message; the log line holds no argument value and no entry text.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py -k "contract or log"`
- [ ] 3.2 Add the middleware.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_serve.py`

## 4. The feedback command (behavior)

Kind: behavior. Reads: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_store.py` (`propose`, `_check_confirm`).
Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py`, the MCP snapshot, generated docs, the skill and its copies.

- [ ] 4.1 Add the failing tests: each op `stale`, `wrong` and `confirm` reaches `propose`; an unknown op is refused; a `confirm` of an entry of another client is refused; `--dry-run` writes nothing; the output escapes control characters.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py -k feedback`
- [ ] 4.2 Add `devops brain feedback` and the tool `brain_feedback`. Regenerate the docs and the snapshot.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py tests/ai/mcp && uv run devops docs check`

## 5. State metrics (behavior)

Kind: behavior. Changes: `src/devops_cli/ai/mcp/remote.py` or a new module of `src/devops_cli/roadmap/`, `tests/roadmap/`, `docs/TELEMETRY.md`.

- [ ] 5.1 Add the failing tests with a fake store: the loop sets `entries`, `hash_bytes`, `hash_bytes_total`, `pending`, `proposal_oldest_age_seconds`, `conflicts_open`, `review_queue_depth`, `task_mode` and `task_last_success_timestamp_seconds`; a failed read keeps the last value; the counter `mcp_requests_total{tool,outcome}` and the histogram `mcp_request_duration_seconds{tool}` move on a call.
  - Verification: `$ uv run pytest -n 2 tests/roadmap -k brain_metrics`
- [ ] 5.2 Add the loop and the series. Document them.
  - Verification: `$ uv run pytest -n 2 tests/roadmap tests/ai/mcp && uv run devops docs check`

## 6. The Secret row (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_secrets.py` (`QdrantJwtSource`). Changes: the same file and `tests/k8s/test_cluster_secrets.py`.

- [ ] 6.1 Add the failing tests: the row `devops/brain-mcp` holds exactly 4 keys; the Qdrant JWT claim is `devops_rag` read-only; the token has a generator; the plan prints no value.
  - Verification: `$ uv run pytest -n 2 tests/k8s/test_cluster_secrets.py`
- [ ] 6.2 Add the row.
  - Verification: `$ uv run pytest -n 2 tests/k8s/test_cluster_secrets.py`

## 7. Manifests, alerts and SLO (behavior)

Kind: behavior. Reads: `k8s/devops/mcp-server/*`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/monitoring/slos/`.
Changes: `k8s/devops/brain-mcp/*` (new), `k8s/devops/kustomization.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/monitoring/slos/brain-mcp.yaml` (new), `k8s/README.md`, `docs/CLUSTER.md`.

- [ ] 7.1 Write the manifests as the issue says: image and args of `mcp-server`, port 8001, label `valkey-client: "true"`, `automountServiceAccountToken: false`, a ServiceAccount with no binding, `RollingUpdate` 1 and 0, no PDB, `/healthz`, a Secret reference with 4 keys and no `envFrom`, and a NetworkPolicy with no in-cluster ingress and egress to `valkey-roadmap` 6379, Qdrant 6333, the gateway 4000, OTLP 4318 and DNS.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run devops k8s validate k8s/devops`
- [ ] 7.2 Add the alerts BrainMcpDown, BrainBytesNearBudget, BrainProposalBacklog, BrainConflictsGrowing and BrainSearchDegraded, and the Sloth spec (28 days, ticket rows). Leave `McpServerUnavailable` as it is.
  - Verification: `$ uv run devops k8s lint k8s/devops/monitoring && uv run pytest -n 2 tests/k8s tests/docs -k "slo or prometheus"`
- [ ] 7.3 Measure `container_memory_working_set_bytes` of the pod during a reload with two caches at the entries budget. Set the limit to the peak plus 30 %, at most 1Gi.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 8. The check of the endpoint (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/mcp_server_check.py`. Changes: that file, `src/devops_cli/commands/k8s/`, `tests/commands/k8s/test_k8s_mcp_server_check.py`.

- [ ] 8.1 Add the failing tests: `--target brain` forwards to Service `brain-mcp`, sends the keyring token and passes when the 7 tool names are listed; a missing tool fails; the default target is unchanged.
  - Verification: `$ uv run pytest -n 2 tests/commands/k8s/test_k8s_mcp_server_check.py`
- [ ] 8.2 Add the target.
  - Verification: `$ uv run pytest -n 2 tests/commands/k8s/test_k8s_mcp_server_check.py`

## 9. Before the merge (agent step)

Pending an agent: before the merge, run `uv run devops config set roadmap.brain.token --generate`, then `uv run devops k8s push-secrets --only devops/brain-mcp --plan`. A second agent reads the plan. Then run the push without `--plan`, and post the result in one comment on #9693. The push does not print a value.

## 10. Documents and spec

- [ ] 10.1 Update `docs/CLUSTER.md`, `k8s/README.md`, `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md` and the project-brain skill with its two copies. Archive the plan.
  - Verification: `$ uv run devops docs check && uv run devops openspec archive 9693-plan-brain-mcp-deployment`
