# Proposal: Serve the brain role from a brain-mcp Deployment (#9693)

## Why

The owner decided on 2026-12-13 that agents, jobs and local clients share one hosted brain (#9643, ADR 0072). #9691 and #9692 closed, so the store and the reads exist. No workstation agent can reach them. Facts at HEAD (`main`, 2026-12-20):

- **No brain role.** `devops mcp serve` serves only `JOB_ROLES` (`planning`, `implementation`, `review`) in `src/devops_cli/ai/mcp/roles.py:27`. `src/devops_cli/commands/mcp.py` has no `--role` option.
- **No write tool in a network role.** A job role holds only read-only tools, so `brain_add` and `brain_update` are in no role.
- **One fixed caller.** `BearerTokenVerifier` names `mcp-gateway` (`_CLIENT_ID`, `src/devops_cli/ai/mcp/remote.py:55`). The server cannot tell one client from another.
- **Wrong place for a brain path.** Deployment `mcp-server` holds cluster credentials, and its token is also in namespace `llm` for Open WebUI.
- **No feedback command.** `_WORKSTATION_OPS` of `brain_store.py:63` already accepts `stale`, `wrong` and `confirm`. No command sends them.
- **No state metrics, alerts or SLO** for a brain server.

## What Changes

- Add `devops mcp serve --role brain`. It serves only `/brain/mcp`, stateless, on port 8001. With no `--role`, the job roles stay as they are.
- Add the role `brain` with 7 tools: `brain_search`, `brain_show`, `brain_list`, `brain_digest`, `brain_add`, `brain_update` and `brain_feedback`. The 3 write tools carry a `proposal_write` flag, and `tools_for_role` admits a write tool only with that flag. The `ops` role is never served over the network.
- Add `devops brain feedback <entry-id> --op stale|wrong|confirm`. It calls `propose`.
- Add the credential `roadmap.brain.token`. `BearerTokenVerifier` takes a `client_id`. With `--role brain` it reads only that token, names the client `ws-1`, and sets the origin class `workstation`. The server refuses to start when the token is missing or shorter than 32 characters.
- Add `contract` and `max_schema` to each brain answer. The server accepts the current and the previous contract.
- Add Deployment, Service, ServiceAccount and NetworkPolicy `brain-mcp` in `k8s/devops/brain-mcp/`, and the Secret row `devops/brain-mcp` in `cluster_secrets.py`.
- Export the state metrics and add the 5 alerts and the Sloth spec `k8s/devops/monitoring/slos/brain-mcp.yaml`.
- Add a check of `/brain/mcp` to `devops k8s mcp-server-check`.
- Make the documents true: `SECURITY.md` (section MCP Server on the Network, and Agent Steps rows for the push, the 90-day rotation and leak containment), `CONTEXT.md` (term "brain endpoint"), `docs/CLUSTER.md`, `k8s/README.md` (secret table and Alerting table), `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/brain.md` and the project-brain skill and its copies.

The change adds one server role, one command and one setting, so it carries spec deltas.

## Capabilities

- New capability `project-brain/endpoint`: the role, the tools, the token, the contract, the telemetry, the gauges, the Secret, the pod rights and the checks.
- Modified capability `mcp-role-server`: the endpoint requirement, the start and 401 requirements, the log requirement and the brain tool list.
- Modified capability `product-monitoring-content`: the project brain alert group and runbook rows.
- Added requirement in `project-brain/service`: the feedback command.
- No delta in `mcp-server-token`, `mcp-server-network-policies` or `mcp-server-cluster-settings`: `mcp-server` does not change.

## Impact

- Deployment `mcp-server` does not change. Open WebUI keeps its connection.
- One new Deployment: 100m CPU and 256Mi memory requested. The limit comes from a measurement (task 7).
- A person does not need to act. An agent pushes Secret `devops/brain-mcp` before the merge (task 9), with a second agent that reads the plan. Two agent steps run after the release (task 11): the live check and the memory peak.
- Size: one pull request, about 2.2 M tokens and 2 agent-days (L), as the issue says.
- Homelab adds the Traefik ingress in dan-petty/homelab#1403. That is out of scope here.

## Feasibility

- #9643, #9692 and #9210 are closed (`devops gh issue view`).
- `propose` takes the workstation ops `stale`, `wrong` and `confirm` (`brain_store.py:63`, `_check_confirm`).
- `check_token` and `_MIN_TOKEN_LENGTH` (`remote.py:53`) exist. `serve_remote` sets `stateless_http=False` today (`remote.py:215`), so the brain role sets it true. The verifier needs one new argument.
- `QdrantJwtSource` exists in `cluster_secrets.py:231`. The Secret row needs the read-only claim for `devops_rag`.
- Task 1.1 of the build reads the FastMCP stateless option and the role mount. If one cannot be done, the item returns with evidence (rule 2).

## Existing Tool Considered

- FastMCP (Apache-2.0) and `mcp` serve the endpoint today, so no new library.
- Sloth builds the SLO rules, as for the other specs in `k8s/devops/monitoring/slos/`.
- The Kubernetes NetworkPolicy, ExternalSecrets and Prometheus rule formats stay as in the repository. No custom tool.
