# Design: #11655

## Decisions

### The write is one function with the result of the store

`brain_writes.send_proposal` takes a `ProposalRequest` and gives a `ProposeResult`, as `propose` does. The command prints both alike. The cluster sets no URL, so the pod never calls itself.

### Two gates, and the client marks what the server cannot know

The server runs the gate on each write. The local gate runs first, with the settings, the private rule file and the environment of the workstation, so a secret never leaves it. The gate also reads the id of the entry, because a caller types it.

Decision 4 of #9643 says that an entry in the scope of a private repository is always private. Decision 8 says that a private source makes an entry private. The pod can check neither. So the client sends one mark:

| Session repository | Repository of the entry | Local gate | `private_source` |
| --- | --- | --- | --- |
| public | public | nothing private | not sent |
| public | public | a private finding | sent |
| private, unknown, or no checkout | each one | each result | sent |
| public | private or unknown | each result | sent |

An unknown visibility counts as private here. A mark that is too much keeps a note private, and an `update` from a public checkout repairs it. A mark that is missing can publish the text of a private repository.

The local finding goes with the write, because the two sides can have different settings: the workstation can know an address of `cloudflare.access.bypass_ips` that the pod does not.

### The refusal names the schema in its text

An answer has the field `max_schema`, and an error of a tool has a text only. `proposal_refusal_text` writes `refused:schema (max_schema 1)` and `refused_schema` reads it. `brain_contract` holds both, as it does for the contract. A server of an older release names none, and it reads schema 1.

### A newer client asks first

The client sends the schema of its record. When the server names a lower one, the client sends the record again at that one. This is one more call only while the client is newer. Schema 1 is not named in the call, so an endpoint with no argument `schema` takes it.

All records have schema 1 today. The release that adds a field to the record must also leave the field out below its schema.

### What happens to a write that fails

| Answer | Exit | Text | Quarantine | Sent again |
| --- | --- | --- | --- | --- |
| refused by the local gate | 1 | the rule | no | no, and it was never sent |
| timeout, 5xx, open breaker | 1 | the endpoint is unavailable | no | no |
| 401, 403, redirect | 1 | the settings to check | no | no |
| store down | 1 | the store of the endpoint is unavailable | no | no |
| `refused:<rule>`, a cap, store full | 1 | the rule | no | no |
| 413 | 1 | the request is too large | `refused:http_413` | no |
| `refused:schema` | 1 | the highest schema | `refused:schema` | once for each higher `max_schema` |

### The quarantine is one file of JSON lines

A line holds the time, the rule, the tool, the arguments, the schema of the record and the `max_schema` of the refusal. The same record replaces its line. After a write that succeeded, the client compares `max_schema` with each `refused:schema` line and sends each older one again:

- The server takes it: the line goes.
- The server refuses it again: the line keeps the new `max_schema`, so only a higher one sends it once more.
- The server does not decide it (an outage, a store that is down): the line stays as it is.

The local gate reads a held text again before it is sent. A failure of this step never reaches the write of the caller. A line with another form stays in the file and is never sent. A file that cannot be read is never replaced, because the held records would go with it.

## Rejected alternatives

- **A retry or a spool after an outage.** ADR 0023 rejected a local spool. The id of a proposal is a hash of its text, so the caller sends it again.
- **A request for `max_schema` before each write.** It doubles the calls of each write for a case that lasts from one release to the next.
- **A resend when `max_schema` is equal.** The server that refused the record refuses it again, on each write.
- **The visibility from the scope on the server.** The pod holds no GitHub key, and the scope does not tell where the text comes from.
- **An unknown visibility as public.** A failed lookup would then publish a private text.
