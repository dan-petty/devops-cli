# Design: #11847

The docs tier has three states. The checkout answers for the second and for the third, as before.

| Case | State | In `unavailable` |
| --- | --- | --- |
| The store gives hits, or searches and gives none | answered | no |
| The text of the search is empty | answered | no |
| `ai.rag.enabled` is false, or `qdrant.url` is not set | off | no |
| The embedding endpoint refuses (401), fails or stops at its limit | failed | yes |
| Qdrant refuses (403), fails or stops at its limit | failed | yes |
| Qdrant does not answer the check before the search | failed | yes |
| The store has no docs collection | failed | yes |

- **A store with no docs collection is a failure.** The tier is on, and no document was searched. The answer is then no proof that the documents do not name the text (#9636). A person who wants no docs tier sets `ai.rag.enabled` to false.
- **The settings decide `off`, and not the failure.** `_open_retriever` gives None for a tier that is off and for a store that does not answer. The search reads the two settings again and takes the reason from them, so no error can look like `off`.
- **The warning has no text of the error.** The error of an embedding call can hold the first characters of the query, and the reply of a server can repeat it. A query can be private. The type and the HTTP status name the cause. The line goes to Loki with the service name `brain-mcp`. It does not go to stderr, so it cannot get into the JSON of the MCP tool.
- **One line for each search.** Each search of the endpoint is a process of its own, and each docs tier has one place that fails. So the log gets one line for each search with a failed docs tier. No job calls the search, so no filter for equal lines is necessary.
- **A refusal costs no time.** The search asks for the embedding once and does not wait after a 401. It sends one query to Qdrant and no second one after a 403. A server that does not answer costs the limit of the tier, as before.
- **The outcome.** The endpoint already counts an answer with a failed tier as `degraded` when the brain index answered. No code of the endpoint changes.
