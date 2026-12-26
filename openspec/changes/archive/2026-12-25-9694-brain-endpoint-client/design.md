# Design: #9694

## Decisions

### The command picks the place, and the client is one module

`roadmap.brain.url` set means the endpoint, and unset means the store. `brain_client.call_brain` is the one function that sends the token. `brain_remote` holds the four reads and gives the types of `brain_service`, so a command prints both alike. The cluster sets no URL, so the pod never calls itself.

### An HTTP status ends the call in the response hook

A probe of fastmcp 4.2.5 with a mock transport showed two requests for each of 401, 302, 500, 404 and 413, and one opaque error for all of them. A response hook of the HTTP client raises the typed error after the first response. The client also follows no redirect, so the token goes to the configured URL only.

| Answer | Error | Breaker | Search | Show, list | Digest |
| --- | --- | --- | --- | --- | --- |
| 401, 403, redirect, egress refusal | refused, names the settings | closed | stops | stops | stops |
| timeout, 5xx, 404, 408, 429, no connection, answer with no contract | unavailable | opens for 60 s | checkout and local tier | stops | last digest, `stale` |
| store down behind the endpoint | store unavailable | closed | the tiers that answer, from the server | stops | last digest, `stale` |
| 413, error of the command | its text | closed | stops | stops | stops |
| contract two apart | the side to upgrade | closed | stops | stops | stops |
| no URL and no store | `not configured` | - | checkout | stops | stops |

A 404 is an outage, because the route of the proxy is away while nobody deployed it.

### The time limit covers the whole call

The timeout of the FastMCP client covers one request. A server that took a request and stayed silent held a client with a timeout of 2 s for 7 s. So `asyncio.timeout` of 10 s covers the name lookup, the handshake and the call. The server budget is 8 s, so the server ends a slow read first.

### The breaker keeps its state in a file

pybreaker takes a storage object. The storage of the client writes the time of the outage when the breaker opens and deletes the file when it closes. The file name holds a hash of the URL, so a corrected URL answers at once. A damaged file, and a time in the future, count as closed.

### The client decides again which entries the session gets

The server takes the repository of the call as the session repository. A session in a public checkout could thus name a private repository and read its entries. So the client reads the origin of the working folder:

| Session repository | Reads of another repository | Entries |
| --- | --- | --- |
| private | each one | each one that the endpoint gives |
| public | a public one only | public |
| unknown, or no checkout | a public one only | public |

GitHub tells the visibility first, because the RAG index keeps the visibility of its last ingest: a repository that turned public would still count as private. The index answers when GitHub does not. The client asks only when an answer holds a private record or when the call names another repository.

A record with no visibility counts as private, except a record of the docs or of the index. The endpoint gives those for a public repository only. `list` always asks for the field `visibility` and removes it again. A dropped entry of `show` gives the text of an unknown id.

### A kept digest carries the visibility of its time

The lines of a digest name no visibility. So the file holds the visibility that the repository had, and the client gives the digest only when it was public or is the same now. The file has the mode 0600.

### The older side sets the contract

The client sends its contract. The refusal of the server names the contract of the server. When that is the one before, the client asks again with it, inside the same time limit. The tool does not run on a refusal, so it runs once. `brain_contract` holds the number, the refusal text and its parser for both sides.

### The brain role declares no output schema

The stdio tool gives a text, so FastMCP declares `{"result": string}`. The middleware of the endpoint replaces the answer with the JSON of the command. The role server now removes the schema of these 7 tools.

## Rejected alternatives

- **A client that ignores the output schema.** It hides the defect for this client, and Claude Code and other MCP clients still fail.
- **A breaker in memory only.** The next command is a new process, so an outage costs 10 s for each call.
- **The endpoint decides alone.** It does not know the session repository. A header with that name would come from the same client, so it proves nothing.
- **The RAG index as the first source of the visibility.** It is stale after a change of the visibility.
- **`mcp.token` as a fallback.** Another namespace holds a copy of it (#9693).
- **A retry after an outage.** The checkout answers at once, and the next call after 60 s tries again.
