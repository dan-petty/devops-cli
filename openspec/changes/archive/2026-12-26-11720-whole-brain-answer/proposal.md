# Proposal: #11720

## Why

The brain endpoint gives a client at most 4,000 characters of each answer, with no error. A page of `devops brain list` holds 14 of its 50 rows, and its cursor names row 50, so 36 rows are lost. `devops brain show` of an entry with a long body says that the brain holds no such entry. The export (#11657) and the push of the local notes (#9696) need each row.

## What Changes

- The brain role gets its own bound of 1,310,720 characters. That is above the largest answer of a command: a search with 10 records of the largest entry.
- The job roles and the stdio server keep 4,000 characters, because a model reads their answer.
- The client stops with an error when the endpoint dropped records, and when the answer is a text and no JSON. Before, it gave the rest as if it were the whole answer.

## Capabilities

### Modified Capabilities

- `mcp-tool-output`: the bound of 4,000 characters is the one of the stdio server and the job roles.
- `project-brain/endpoint`: the bound of the brain role.
- `project-brain/service`: a cut answer is an error of the client.

## Impact

- Source: `src/devops_cli/ai/mcp/server.py` reads the bound from a context variable, `src/devops_cli/ai/mcp/brain_endpoint.py` sets it for one call, `src/devops_cli/config/constants.py` holds the number, and `src/devops_cli/roadmap/brain_client.py` checks the answer.
- A new client gets an error from an endpoint of an older release for each answer above 4,000 characters. The pod needs the release of this change before a person sets `roadmap.brain.url`.
- An older client gets the whole answer from a new endpoint. The contract stays 1.
- No setting, metric or manifest changes.

## Feasibility

**Premise verdict:** holds

The code was read on 2026-12-26 at d6fb2bacc, and the tests of this change failed before the fix.

- **The bound is in the shared path.** `_run_mcp_cmd` bounds each command output with `CONST_MCP_MAX_COMMAND_OUTPUT_CHARS` (#9766), and a role server runs the tool objects of the stdio server.
- **The client does not read `_meta.dropped`.** No code of `src/devops_cli/roadmap/` names the field.
- **The tests of #9694 use short answers**, so they pass.
- **The mask is fast enough.** `mask_secrets` takes 0.4 s for 1.2 million characters.

## Existing Tool Considered

The bound of #9766 stays and gets its limit from `contextvars.ContextVar` of the standard library, which the repository uses for other values of one call. FastMCP copies the context to the thread of the tool. FastMCP has a middleware that limits a response, and it only cuts, so it does not help here. Build cost: about 150k tokens and 2 agent-hours. Internal code deleted: none.
