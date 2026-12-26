# Design

## Context

The brain holds one entry for an identifier. The identifier of a note has the client, the harness, the repository and the name of the note, and not the scope. When the accept step writes the text of a note in another scope, the entry moves there. So an entry is in one scope, and a text of the same note can wait in another one.

## Decisions

### D1. The caller names the scope

The command gets the option of `brain add`. The store does not search the other scope by itself. A tombstone deletes a waiting text at once and ends an entry with no review, so it must touch only what its caller named. The client knows the scope: the list of its own ids gives it for each entry and each proposal.

### D2. The call holds a repository also for the owner scope

The endpoint makes `repo` a required argument of each tool. A mark of the owner scope has no repository in its request, so the command gives the one of `--repo` or of the checkout, as `brain add` does. It does not change what the mark does.

`send_proposal` uses this value only for a request whose scope is `owner`. So a caller cannot send a request for one repository to another one.

### D3. The refusal of the server protects an older endpoint

The refined design of the issue wants a read of the tool list before the call. This change does not do that read:

- Each release of the endpoint refuses an unknown argument before it starts a command. The argument contract of the MCP server is older than the endpoint.
- #11734 relies on the same refusal for `brain add --owner-scope`. A second mechanism would guard the same case.
- The read costs one more request for each mark, and the endpoint can change between the read and the call. The client must handle the refusal in both designs.

A test holds the result: an endpoint with no such argument starts no command and holds no proposal.

### D4. The error says to upgrade the endpoint

The text of the server says to remove the argument. A caller that follows it sends a tombstone for the repository, where a text of the same note can wait. So the client gives its own text, for each argument that an older endpoint does not know. The client keeps no copy of the call, as for each failed write. The quarantine holds records that the server refused for their schema, and this call has no newer schema.

## Rejected alternatives

- **A `--scope` option.** `brain add` has `--owner-scope`, and one name for one thing is easier for a caller.
- **`owner` as a value of `--repo`.** The endpoint takes an owner/name there, and an older endpoint would answer with the text of a wrong repository name.
