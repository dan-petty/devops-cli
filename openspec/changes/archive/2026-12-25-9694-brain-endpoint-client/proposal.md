# Proposal: #9694

## Why

The Deployment `brain-mcp` serves the project brain at `/brain/mcp` (#9693), and no local client calls it. A workstation holds no password of `valkey-roadmap`, so `devops brain search` gives only the hits of its own checkout and says `unavailable`, and `show`, `list` and `digest` give nothing. The items #9695 to #9698 and #9700 need a client.

## What Changes

- The setting `roadmap.brain.url` names the endpoint. It has no default, and it takes HTTPS, or HTTP to a loopback address.
- `devops brain search`, `show`, `list` and `digest` read the endpoint when the setting is set. The stdio MCP tools start these commands, so they read it too.
- The client implements the failure table of #9643 (decision 6) for the reads: a refused credential, an outage with a breaker of 60 s, a store that is down behind the endpoint, a contract that does not match, and no configuration.
- The client gives a private entry to a session of a private repository only.
- The tools of the brain role declare no output schema. The schema that they declare today does not match their answer, so each MCP client that checks it refuses the answer.

This change is the first of three. It holds the reads. Two parts wait for their own item, because one pull request with all of them is too large for one review:

- the writes (#11655): `add`, `update` and `feedback` through the endpoint, the privacy gate before the send, and the quarantine;
- `devops brain status` and `devops brain export` (#11657).

## Capabilities

### Modified Capabilities

- `project-brain/service`: where a workstation reads, what each failure gives, and which entries a session gets.
- `project-brain/endpoint`: an MCP client accepts the answer of a brain tool.

## Impact

- Source: `src/devops_cli/roadmap/brain_contract.py`, `brain_client.py` and `brain_remote.py` are new. `src/devops_cli/commands/brain.py` picks the endpoint or the store. `src/devops_cli/ai/mcp/remote.py` drops the output schema of the brain role.
- Setting: `roadmap.brain.url`. Metric: `devops_cli_brain_client_calls_total{outcome}`.
- State folder of the user: one breaker file for each URL and one digest for each call form, under `~/.local/state/devops-cli/brain/`.
- `devops brain search` with no store says `not configured` and no longer `unavailable`. `show`, `list` and `digest` stop with that text.
- The endpoint of release 0.427.0 does not work with this client or with another MCP client that checks the answer. The pod needs the release of this change first.
- No manifest changes.

## Feasibility

**Premise verdict:** holds in part

The body of the item is of 2026-12-13. The code was read, and a fastmcp 4.2.5 client called the app of the endpoint on loopback on 2026-12-25.

What exists: the endpoint with its 7 tools, `contract` and `max_schema` in each answer, `roadmap.brain.token`, the commands `list`, `digest` and `feedback`, the server budget of 8 s, the privacy gate and the function `allowed_visibility`.

What is different now:

- **The answer fails the check of the client.** The first call gave `Invalid structured content returned by tool brain_search: 'result' is a required property`. The cause is in the endpoint, so the fix is there.
- **A private session gets no private entry from the endpoint today.** The server refuses the shared index of each repository that is not public (`_can_read_shared_index`, #9678), because the pod has no task repository. No tool takes a private scope, and no hit names its scope. So the row "private session repository" of decision 5 needs a change of the server (#11659).
- **The refusal is `refused:schema`, not `refused_schema`.** `brain_add` takes no schema, so a client cannot write at `max_schema`. This belongs to the part with the writes.
- **The breaker and the last digest need a file.** Each command and each stdio tool call is its own process, so a state in memory never reaches the next call.
- **The stdio server needs no change.** Its brain tools start the commands.
- **`brain_index_for` still gives None with no store.** A job with no `roadmap.state.url` needs that. Only the words "as on a workstation" go.

## Existing Tool Considered

FastMCP `Client` with `StreamableHttpTransport` makes the call, pybreaker holds the breaker, and platformdirs names the state folder. Each one is in use in this repository. FastMCP does not try to classify an HTTP status: a 401 gave two requests and an `MCPError` with no cause, so a response hook of the HTTP client reads the status. Build cost: about 600k tokens and 1 agent-day. Internal code deleted: none, because the store path stays for the jobs.
