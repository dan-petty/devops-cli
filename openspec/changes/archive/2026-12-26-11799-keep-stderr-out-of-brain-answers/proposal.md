# Proposal: #11799

## Why

With `roadmap.brain.url` set, `devops brain search`, `list` and `digest` fail against the live endpoint of v0.436.2: "it is a text and no JSON". The MCP dispatcher joins the stderr of a command to its stdout. In the pod, each command that opens the vector store writes the Python warning "Api key is used with an insecure connection" to stderr, because the store has plain HTTP inside the cluster. So the answer is JSON and more lines, and the client refuses it.

## What Changes

- The child of each MCP tool call runs with `-W ignore`, so no Python warning of a library enters an answer or an error.
- The answer of a brain tool is the stdout alone when its command succeeds, because the client parses it. The server logs the count of the lines on stderr.
- The client finds the error of a store that is down also behind other lines.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-dispatch`: the argv of the child.
- `project-brain/endpoint`: what an answer holds.
- `project-brain/service`: how the client reads the error of the store.

## Impact

- The other MCP servers still give both streams, because a model reads them. They lose the Python warnings only.
- The endpoint needs the new release. A client of this release cannot read an endpoint of v0.436.2.
- `devops_cli.ai.mcp.dispatcher` logs a warning for each brain call that writes to stderr. A healthy pod writes none.

## Feasibility

Read on 2026-12-26 through a port-forward to `brain-mcp` v0.436.2. The answer of `brain_list` has the key `output` with `{"entries": [], "next_cursor": null}` and four lines of the warning. The answers of `brain_search` and `brain_digest` have the same form, and the server counted each call as `ok`.

## Existing Tool Considered

`-W ignore` of Python keeps the warnings of libraries out of a process. For the other lines, the change uses a context variable, as the bound of the answer does. Cost: about 25,000 tokens and 1 hour.
