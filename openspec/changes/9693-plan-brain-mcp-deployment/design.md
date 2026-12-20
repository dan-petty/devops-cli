# Design

The design of the endpoint is decision 6 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`), and the alerts are its decision 11. This file records what this change decides on top of those.

## Decisions

1. **One role table, one flag.** `roles.py` gets `ROLE_BRAIN` and the tuple `BRAIN_TOOLS` of 7 names. `JOB_ROLES` does not change, so `mcp-server` serves what it served. `tools_for_role("brain", tools)` returns the 4 read tools and the 3 tools that carry `proposal_write`. A tool of another kind is refused. The flag lives in the exposure table next to the existing read flag, so one table says what a role may hold.
2. **`--role` selects the server.** `serve_remote` takes the role. With `brain`, it mounts one endpoint, `/brain/mcp`, with `stateless_http`, and no job role. A test lists the tools of each role and the two paths.
3. **The verifier names the client.** `BearerTokenVerifier(token, client_id)`. The job roles pass `mcp-gateway`. The brain role passes `ws-1`. The comparison stays in constant time. A request without the known token gets 401 before a tool runs. The server never reads `mcp.token` for the brain role, so that token gets 401 on `/brain/mcp`.
4. **The origin comes from the token.** A brain write tool calls `propose` with the `Caller` of the verifier: origin class `workstation`, client `ws-1`. The tool arguments cannot set the client or the origin class.
5. **Contract in one middleware.** A middleware adds `contract` (integer, 1) and `max_schema` (`brain_store.SCHEMA`) to each JSON answer of the brain role. It accepts a request with the current or the previous contract and refuses an older one with an upgrade message. A test runs a request with each value.
6. **State loop.** One background task runs every 60 s in the brain role only. It reads the store and sets the gauges of S13. It never raises: a failed read keeps the last value and counts one error. The tool counters and the duration histogram come from the same middleware that adds the contract.
7. **Logs.** The audit middleware logs the tool, the client, the outcome and the duration. It logs no argument and no entry text.
8. **The pod holds 4 values.** The Secret row has the token, the `brainmcp` password of `valkey-roadmap`, a Qdrant JWT with `devops_rag: r`, and an embedding-only gateway key. The Deployment reads them as the variables of `roadmap.brain.token`, `roadmap.state.password`, `qdrant.api_key` and `ai.api_key`. It has no `envFrom`.
9. **Memory limit by measurement.** Task 7 measures the peak while two caches are held at the entries budget, and sets the limit to the peak plus 30 %, at most 1Gi. Until then, the manifest holds the request of 256Mi and a limit of 1Gi.
10. **Check.** `devops k8s mcp-server-check --target brain` forwards to Service `brain-mcp`, sends the keyring token and expects the 7 tool names. The default target stays `/planning/mcp`.

## Rejected alternatives

- **A brain path on `mcp-server`.** It would use a token that a second namespace holds, in a pod with cluster credentials. Decision 6 of #9643 rejected it.
- **A write tool in a job role.** A job uses the library and needs no network path.
- **One token for each tool.** One client has one token. A second workstation client gets its own token later.
- **A PodDisruptionBudget.** On 1 replica it blocks a node drain.
