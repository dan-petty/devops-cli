# Tasks

## 1. The brain role and its tools (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/tools.py` (`ToolEntry`, `TOOLS`), `src/devops_cli/ai/mcp/roles.py` (`tools_for_role`), `src/devops_cli/ai/mcp/remote.py` (`serve_remote`), `src/devops_cli/config/constants.py` (exposure rows).
Changes: those files, `src/devops_cli/commands/mcp.py`, `src/devops_cli/lang/en/help.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/ai/mcp/test_mcp_http.py`.

- [ ] 1.1 Read how `serve_remote` mounts a role and how FastMCP sets a stateless endpoint. If a stateless brain endpoint cannot be mounted, stop and return the item with the evidence.
  - Verification: `$ rg -n "stateless_http|_ENDPOINT_PATH|def serve_remote" src/devops_cli/ai/mcp/remote.py`
- [ ] 1.2 Add the failing tests. In `test_mcp_roles.py`: the brain role holds the 7 tools; a write tool with no `proposal_write` flag stays out; no job role holds a brain write tool; the job tables do not change. In `test_mcp_http.py`: under `--role brain`, `/brain/mcp` answers and `/planning/mcp` and `/ops/mcp` give 404; with no `--role`, the three job paths answer and `/brain/mcp` gives 404; `/healthz` answers 200 with a store that does not answer; the schema of each brain tool holds no parameter named `secret` or `url`.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_http.py -k brain`
- [ ] 1.3 Add `proposal_write` and `HOLDER_BRAIN` to the registry, `ROLE_BRAIN`, the brain branch of `tools_for_role`, the `--role` option, the stateless mount and the help text. Update the stdio listing of the brain domain.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp tests/roadmap/test_roadmap_tools.py`

## 2. Token and caller (behavior)

Kind: behavior. Reads: `src/devops_cli/config/env.py` (`CREDENTIALS`), `src/devops_cli/config/settings.py`, `src/devops_cli/ai/mcp/remote.py` (`BearerTokenVerifier`, `check_token`).
Changes: those files, `tests/security/test_config_declarations.py`, `tests/ai/mcp/test_mcp_http.py`, `tests/security/`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

- [ ] 2.1 Add the failing tests: a request with `roadmap.brain.token` passes as `ws-1` with origin class `workstation`; the value of `mcp.token` gets 401; no token gets 401; neither runs a tool; a token of 31 characters stops the start with exit code 1 and a token of exactly 32 starts; a brain write has client `ws-1` even when an argument names `ws-2`; the client of the brain role never retries a 401; the exact-value gate refuses a text that holds the value of each of the 4 pod variables (`roadmap.brain.token`, `roadmap.state.password`, `qdrant.api_key`, `ai.api_key`) with the label `secret_value`.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py tests/security -k "brain or secret_value"`
- [ ] 2.2 Add the credential, the `client_id` argument and the brain token read. Declare the variable in `tests/security/test_config_declarations.py`. Regenerate the docs.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py tests/security/test_config_declarations.py && uv run devops docs check`

## 3. Contract, logs and spans (behavior)

Kind: behavior. Changes: `src/devops_cli/ai/mcp/remote.py` (middleware), `tests/ai/mcp/test_mcp_http.py`.

- [ ] 3.1 Add the failing tests: each answer holds an integer `contract` and an integer `max_schema`; the current and the previous contract pass; an older contract gets the upgrade message; after `brain_add` with a canary body, the log records name the tool, the client and the outcome, and no log record and no span holds the canary.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py -k "contract or telemetry"`
- [ ] 3.2 Add the middleware and the span fields.
  - Verification: `$ uv run pytest -n 2 tests/ai/mcp/test_mcp_http.py`

## 4. The feedback command (behavior)

Kind: behavior. Reads: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_store.py` (`propose`, `_check_confirm`).
Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py`, the MCP snapshot, generated docs, the skill and its copies.

- [ ] 4.1 Add the failing tests: each op `stale`, `wrong` and `confirm` writes one pending proposal; an op outside the 3 exits with code 2; a `confirm` of an entry of another client is refused; `--dry-run` writes nothing; the output escapes control characters; a store outage gives a partial `brain_search`, not an error.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py tests/roadmap/test_brain_service.py -k "feedback or outage"`
- [ ] 4.2 Add `devops brain feedback` and the tool `brain_feedback`. Regenerate the docs and the snapshot.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py tests/ai/mcp && uv run devops docs check`

## 5. State metrics (behavior)

Kind: behavior. Changes: a new module of `src/devops_cli/roadmap/` for the loop, `src/devops_cli/ai/mcp/remote.py`, `tests/roadmap/`, `docs/TELEMETRY.md`.

- [ ] 5.1 Add the failing tests with a fake store: the loop sets `entries`, `hash_bytes`, `hash_bytes_total`, `pending`, `proposal_oldest_age_seconds`, `conflicts_open`, `review_queue_depth`, `task_mode` and `task_last_success_timestamp_seconds`; a failed read keeps the last value; `mcp_requests_total{tool,outcome}` and `mcp_request_duration_seconds{tool}` move on a call. Use the `clock` fixture, no real sleep.
  - Verification: `$ uv run pytest -n 2 tests/roadmap -k brain_metrics`
- [ ] 5.2 Add the loop and the series. Document them.
  - Verification: `$ uv run pytest -n 2 tests/roadmap tests/ai/mcp && uv run devops docs check`

## 6. The Secret row (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_secrets.py` (`QdrantJwtSource`). Changes: the same file and `tests/k8s/test_cluster_secrets.py`.

- [ ] 6.1 Add the failing tests: the plan of `devops/brain-mcp` holds the 4 keys and no other; the Qdrant claim is read-only for `devops_rag`; the token has a generator; the plan prints no value; the rows of `devops/mcp-server` do not change.
  - Verification: `$ uv run pytest -n 2 tests/k8s/test_cluster_secrets.py`
- [ ] 6.2 Add the row.
  - Verification: `$ uv run pytest -n 2 tests/k8s/test_cluster_secrets.py`

## 7. The check of the endpoint (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/mcp_server_check.py`. Changes: that file, `src/devops_cli/commands/k8s/`, `tests/commands/k8s/test_k8s_mcp_server_check.py`.

- [ ] 7.1 Add the failing tests for the new option `--target`: `brain` forwards to Service `brain-mcp` port 8001 path `/brain/mcp`, sends the keyring token and passes when the 7 tool names are listed; a missing tool fails and is named; the default target still calls `/planning/mcp` of Service `mcp-server`; the request timeout is longer than `roadmap.brain.server_budget_seconds`.
  - Verification: `$ uv run pytest -n 2 tests/commands/k8s/test_k8s_mcp_server_check.py`
- [ ] 7.2 Add the option and the target.
  - Verification: `$ uv run pytest -n 2 tests/commands/k8s/test_k8s_mcp_server_check.py`

## 8. Alerts and SLO (behavior)

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`, `k8s/devops/monitoring/slos/`.
Changes: those files, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/devops/monitoring/slos/brain-mcp.yaml` (new), `k8s/README.md`.

- [ ] 8.1 Add the failing promtool cases: for each of `BrainMcpDown`, `BrainBytesNearBudget`, `BrainProposalBacklog`, `BrainConflictsGrowing` and `BrainSearchDegraded`, one case that fires it and one that keeps it quiet, and one runbook row for each in `k8s/README.md`.
  - Verification: `$ uv run pytest -n 2 tests/prometheus/test_k8s_monitoring_alerting.py -k brain`
- [ ] 8.2 Add the alerts to the group `project-brain` and the Sloth spec (28 days, ticket rows only; availability and latency as the issue says). Leave `McpServerUnavailable` as it is.
  - Verification: `$ uv run pytest -n 2 tests/prometheus tests/docs -k "brain or slo"`

## 9. Manifests (behavior)

Kind: behavior. Reads: `k8s/devops/mcp-server/*`. Changes: `k8s/devops/brain-mcp/*` (new), `k8s/devops/kustomization.yaml`, `k8s/README.md`, `docs/CLUSTER.md`.

- [ ] 9.1 Write the manifests as the issue says: image and args of `mcp-server`, port 8001, label `valkey-client: "true"`, `automountServiceAccountToken: false`, a ServiceAccount with no binding, `RollingUpdate` 1 and 0, no PDB, `/healthz`, a Secret reference with 4 keys and no `envFrom`, requests 100m and 256Mi with a limit of 1Gi, and a NetworkPolicy with no in-cluster ingress and egress only to `valkey-roadmap` 6379, Qdrant 6333, the gateway 4000, OTLP 4318 and DNS. The failing step is a `kubeconform` and `kube-linter` run that fails while the folder is absent from `kustomization.yaml`. No test asserts a manifest value. The reviewing agent reads the kustomize build of `k8s/devops` and confirms that it holds no ingress rule and the 5 egress targets.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 10. Documents and spec

- [ ] 10.1 Update `SECURITY.md` (section MCP Server on the Network, and Agent Steps rows for the push, the 90-day rotation and leak containment), `CONTEXT.md` (term "brain endpoint"), `docs/CLUSTER.md` (a section beside `mcp-server`), `k8s/README.md` (secret table and Alerting table), `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/brain.md` and the project-brain skill with its two copies. Archive the plan.
  - Verification: `$ uv run devops docs check && uv run devops openspec archive 9693-plan-brain-mcp-deployment`

## 11. Before the merge

- Pending an agent: before the merge, an agent runs `uv run devops config set roadmap.brain.token --generate`, then `uv run devops k8s push-secrets --only devops/brain-mcp --plan`. A second agent reads only the plan, which holds no value. The first agent then runs the push without `--plan` and posts the result in one comment on #9693. The push prints no value.

## 12. After the release

- Pending an agent: after the release that holds this change is live, at the earliest 1 hour after it and at the latest 24 hours after it, an agent runs `uv run devops k8s mcp-server-check --target brain`. The command lists the 7 brain tools. The agent also connects to port 8001 of Service `brain-mcp` from a pod of another workload of namespace `devops` and confirms that the connection times out. The agent posts the result in one comment on #9693.
- Pending an agent: after the release is live and a rollout of Deployment `brain-mcp` has run, at the earliest 1 hour after the release and at the latest 7 days after it, an agent runs the PromQL query `max_over_time(container_memory_working_set_bytes{namespace="devops",container="brain-mcp"}[1h])`. The agent files a follow-up item that holds the peak and the new limit (the peak plus 30 %, at most 1Gi).
