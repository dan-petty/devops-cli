# Design

The design of the endpoint is decision 6 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`), and the alerts are its decision 11. This file records what this change decides on top of those.

## Decisions

1. **One registry, one flag.** The registry `TOOLS` in `src/devops_cli/roadmap/tools.py` is the one table of names. `ToolEntry` gets the field `proposal_write` (default false) and the holder `HOLDER_BRAIN`. The 4 read tools hold `HOLDER_BRAIN` and `read_only`. The 3 write tools hold `HOLDER_BRAIN` and `proposal_write`, and their `read_only` is false. `roles.py` gets `ROLE_BRAIN`. `JOB_ROLES` does not change, so `mcp-server` serves what it served, and no job role holds a `HOLDER_BRAIN` write tool. The job roles keep `brain_search` and `brain_show` as today, so `mcp-server` does not change. `tools_for_role("brain", tools)` returns a tool of the registry that holds `HOLDER_BRAIN` and is read-only or carries `proposal_write`. A write tool with no flag stays out. The exposure rows of `constants.py` already hold `brain_list` and `brain_digest`. The task adds the rows of the 3 write tools only if the listing check needs them.
2. **`--role` selects the server.** `serve_remote` takes the role. With `brain`, it mounts one endpoint, `/brain/mcp`, with `stateless_http=True` (it is false today, `remote.py:215`), and no job role. `/planning/mcp` and `/ops/mcp` give 404. `/healthz` answers 200 and reads no store. A test lists the tools of each role and the paths.
3. **The verifier names the client.** `BearerTokenVerifier(token, client_id)`. The job roles pass `mcp-gateway`. The brain role passes `ws-1`. The comparison reuses `check_token` and `hmac.compare_digest` as the job roles do. The builder writes no new compare. A request without the known token gets 401 before a tool runs. The server never reads `mcp.token` for the brain role, so that token gets 401 on `/brain/mcp`.
4. **The origin comes from the token.** A brain write tool calls `propose` with the `Caller` of the verifier: origin class `workstation`, client `ws-1`. The tool arguments cannot set the client or the origin class.
5. **A store outage is a partial answer.** `search_brain` already marks a failed tier `unavailable` (#9692). The brain role adds no other path, so a down store gives the entries of the other tiers and no error. The check of this rule is a test with a failing store fake.
6. **Server budget below the client timeout.** The server budget is `roadmap.brain.server_budget_seconds` (8 s). The request timeout of the brain target of `mcp-server-check` is a constant above it, and a test compares the two. The local client of #9694 reads the same rule.
7. **No secret or URL parameter.** A test reads the schema of the 7 tools. No parameter name holds `secret` or `url`, and no description asks for a credential.
8. **Contract in one middleware.** A middleware adds `contract` (integer, 1) and `max_schema` (`brain_store.SCHEMA`) to each JSON answer of the brain role. It accepts a request with the current or the previous contract and refuses an older one with an upgrade message. A test runs a request with each value.
9. **State loop.** One background task runs every 60 s in the brain role only. It reads the store and sets the gauges of S13. It never raises: a failed read keeps the last value and counts one error. The tool counters and the duration histogram come from the same middleware that adds the contract.
10. **Logs and spans.** The audit middleware logs the tool, the client, the outcome and the duration. The span of the call holds the same fields. Neither holds an argument or entry text. A test reads both after a `brain_add` with a canary body.
11. **The pod holds 4 values.** The Secret row has the token, the `brainmcp` password of `valkey-roadmap`, a Qdrant JWT with `devops_rag: r`, and an embedding-only gateway key. The Deployment reads them as the variables of `roadmap.brain.token`, `roadmap.state.password`, `qdrant.api_key` and `ai.api_key`. It has no `envFrom`.
12. **Memory limit by measurement.** At first, the manifest holds the request of 256Mi and a limit of 1Gi. After the release, an agent measures the peak during a rollout (task 11) and files a follow-up item with the new limit: the peak plus 30 %, at most 1Gi. The measure needs the live pod, so it cannot run before the merge.
13. **Check.** `devops k8s mcp-server-check --target brain` forwards to Service `brain-mcp`, sends the keyring token and expects the 7 tool names. The default target stays `/planning/mcp` of Service `mcp-server`.
14. **Gate test.** The exact-value gate of #9687 reads `CREDENTIALS`. A test sends the value of each of the 4 variables of the pod to the gate and expects the label `secret_value`. No new gate code is expected. If a variable is missing from the gate, the build adds it to `CREDENTIALS`.
15. **No test asserts a manifest value** (`docs/TESTING.md`). The manifest rules (no token mount, no `envFrom`, no binding) are checked by `kubeconform` and `kube-linter` and by the Secret plan test, not by a test that reads the YAML.

## Rejected alternatives

- **A brain path on `mcp-server`.** It would use a token that a second namespace holds, in a pod with cluster credentials. Decision 6 of #9643 rejected it.
- **A write tool in a job role.** A job uses the library and needs no network path.
- **One token for each tool.** One client has one token. A second workstation client gets its own token later.
- **A PodDisruptionBudget.** On 1 replica it blocks a node drain.
