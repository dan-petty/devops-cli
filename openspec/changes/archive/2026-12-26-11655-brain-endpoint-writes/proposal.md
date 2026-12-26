# Proposal: #11655

## Why

Since #9694 a workstation reads the project brain through the endpoint of `roadmap.brain.url`. `devops brain add`, `update` and `feedback` still write to the store of `roadmap.state.url`. A workstation holds no password of that store, so each write ends with an error. The push of the local memories (#9696) needs the writes.

## What Changes

- With the URL set, the three write commands send one tool call to the endpoint. The stdio MCP tools start these commands, so they do the same.
- The privacy gate runs on the workstation before the request. A text that it refuses is not sent.
- The write tools take two new arguments. `private_source` tells the store that the text comes from a repository that is not public. `schema` names the schema of the record.
- The client sends `private_source` unless the session repository and the repository of the entry are both known as public and the local gate finds nothing private.
- An outage, a refused credential and a store that is down each exit 1 with their own text. No write is repeated or kept.
- A record that the endpoint refuses for its size or its schema goes to `quarantine.jsonl` in the state folder of the user. A higher `max_schema` sends the record that failed for its schema again, once.
- A client that is newer than the server writes at the `max_schema` of the server.

## Capabilities

### Modified Capabilities

- `project-brain/service`: where a write goes, what the client checks and marks, and what each failure gives.
- `project-brain/endpoint`: the two arguments of the write tools.
- `project-brain/durable-entries`: the name of the refusal is `refused:schema`, as the code gives it.

## Impact

- Source: `src/devops_cli/roadmap/brain_writes.py` is new. `src/devops_cli/commands/brain.py` picks the endpoint or the store for a write. `src/devops_cli/roadmap/brain_client.py` gives the contract and `max_schema` of an answer to its caller. `src/devops_cli/roadmap/brain_contract.py` holds the text of a refused proposal for both sides.
- State folder of the user: `~/.local/state/devops-cli/brain/quarantine.jsonl` and its lock file.
- An endpoint of an older release takes the writes of a public session. It refuses the argument `private_source`, so a write of any other session fails there and is never sent without its mark.
- No setting, metric or manifest changes.

## Feasibility

**Premise verdict:** holds

The code was read on 2026-12-26 at 2840bb7ab.

- **The writes call the store.** `_send` in `src/devops_cli/commands/brain.py` calls `propose` with each setting.
- **A refusal carries no `max_schema`.** The middleware adds the field to the JSON of an answer. A refused proposal exits 1, so the client gets a text. The text now names the highest schema.
- **The server cannot know a private repository.** The pod holds no GitHub key, and `propose` calls `gate_text` with no `private_source`. The accept step copies `gate_private` from the pending record and runs the gate again for its refusals only, so one mark at the write is enough.
- **The label is `refused:schema`.** The design of #9643 and one requirement say `refused_schema`.

## Existing Tool Considered

The client of #9694 makes the call, `gate_text` is the gate, filelock serializes the changes of the quarantine, and platformdirs names the state folder. Each one is in use in this repository. No tool covers the quarantine: it is one JSON file of a few lines. Build cost: about 400k tokens and half an agent-day. Internal code deleted: none, because the jobs and the pod write to the store.
