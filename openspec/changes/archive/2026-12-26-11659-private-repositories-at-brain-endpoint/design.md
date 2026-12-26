# Design

## Decisions

### The store login is the role

The endpoint needs one more right than a job: the private entries of each repository of `service.repos`. A setting of its own for this right would be a value that a process in a job pod can set. The store login is a value that a process can set too, but the store checks it. So a process is the endpoint when `roadmap.state.username` is `brainmcp`, and this opens only what the store gives over that login:

- the hash `brain-entries` and the pending proposals, which the ACL gives to `brain` and `brainmcp` only;
- the brain index `brain-item`, which is read over the same login.

A refused login and a store that does not answer give no entry. The search then names the tiers in `unavailable`, as each outage does. The docs tier reads Qdrant, which has no such login, so the docs tier never asks for the role.

### `service.repos` is the list of the endpoint

The operator already names the repositories of the service there. The list decides for a public repository too, so a repository outside it gives an empty answer in each case. The same list limits the named scope.

### The client applies the rule again

The server does not know the session. It takes the repository of the call as the session repository. So the client calls `allowed_visibility` with the repository of the working folder for each private hit, and the scope of the hit decides. One function holds the rule for both sides.

| Session | Reads | Private hits |
| --- | --- | --- |
| private | its repository | of its repository and of the owner scope |
| private | another private repository | of the owner scope; of the other repository only when the call names it as the private scope |
| public, unknown, or no checkout | a public repository | none; those of the named scope when the call names one, marked private |
| public, unknown, or no checkout | a private repository | refused before the call; only its own entries when the call names it as the private scope too |

The second row narrows #9694, where a private session got each private entry that the endpoint gave.

### An index entry carries its scope and its visibility

An entry of the brain index held no visibility, because the server gave the index of a public repository only. The endpoint now marks each one. An unknown visibility counts as private. A record with no mark comes from an endpoint before this change, and the client takes it as public, because that endpoint gave no other.

### The digest names the visibility that decided it

A line of the digest names no visibility. The server reads it from the RAG index, which keeps the visibility of the last ingest. When the repository turned public after that, the server gives private lines. So the answer names the visibility, and the client gives no line when the session may not read a private entry of the repository. It keeps no such digest for an outage.

## Threat model

The asset is the private durable entries, the pending proposals and the private brain index of `service.repos` and of the owner scope.

| Caller | Before | After |
| --- | --- | --- |
| holder of `roadmap.brain.token` who can reach the endpoint | the public entries of each public repository and of the owner scope, and the start digest and the index of a public repository | all entries and the own pending proposals of `ws-1` for each repository of `service.repos` and for the owner scope, private ones too. The holder can name each repository and each scope. No document of a private repository, no repository outside `service.repos`, and no write but a pending proposal |
| job role (`/planning/mcp` and the other two) | public entries that its login can read, and its task repository | the same. The role publishes no `private_scope`, the server refuses a call that gives one, and its login `router` cannot read the durable entries |
| process in a job pod that sets `DEVOPS_CLI_ROADMAP_STATE_USER=brainmcp` | nothing | nothing. It does not hold the password of `brainmcp`, so the store refuses the login. The runner Job holds no store password at all (ADR 0072) |
| public session, no scope named | public entries | public entries |
| public session, `--private-scope <scope>` | not possible | the private entries of that one scope too, each one marked private |
| private session | public entries | the entries of its repository and of the owner scope, private ones marked |

**One token opens all private entries.** The client guard stops a session that asks by mistake. It does not stop the holder of the token. What limits the holder: the token is in the keyring of the workstations and in Secret `devops/brain-mcp` only, the NetworkPolicy gives the pod no ingress from the cluster, and the privacy gate refuses a secret value at the write. #9643 has one workstation client, so one token is one trust level.

**An agent can name a scope itself.** Text that an agent reads can ask it to name a private scope. Decisions 5 and 8 of #9643 accept that a call names the scope. The mark `private` tells the agent not to publish the hit, and nothing enforces it after the answer.

**The RAG index in Qdrant.** The NetworkPolicy of the namespace lets each pod open TCP 6333 of Qdrant, and Qdrant asks for a key. The key that reads `devops_rag` is in Secret `devops/devops-cli`, which the pods with `envFrom` of that Secret load, and in Secret `devops/brain-mcp`. The runner Job holds no Qdrant key (#6518). A pod with the key can read each chunk of the collection, also of a private repository, because the scope of a RAG search is a filter of the client code. This change adds nothing to that: no pod gets a key or a route, and the docs tier does not ask for the role. A test puts a private chunk behind the role and gets no document from it.

**The name of a role in the call.** No argument, header or path sets the login. A test sends the names as arguments and as headers to the endpoint of a job role and gets no private entry.

## Rejected alternatives

- **A setting or a variable for the role.** A process in a job pod can set its own environment, and nothing would check the value.
- **`can_read_repository` with the role as a second rule.** The RAG search uses the same function, so the docs tier would give documents of a private repository.
- **The session repository as an argument of the call.** The server cannot check it, and an old server refuses the call. The client knows the session, so it filters.
- **The wide client rule of #9694.** It gives a session of one private repository the entries of all others. Decision 5 gives it its repository and the owner scope.
- **A longer client table instead of `allowed_visibility`.** Two copies of one rule drift apart.
