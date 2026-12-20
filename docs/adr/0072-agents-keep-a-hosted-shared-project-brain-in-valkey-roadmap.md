---
status: accepted
date: 2026-12-13
decision-makers: [owner]
issue: 9643
tracker: 4624
supersedes: ["0023"]
amends: ["0025"]
kind: tool
body-hash: 4322ac50580db6000c0dc5c9e9d0de7ee994a4746cb9549d67a43b573760e225
---

# Agents keep a hosted shared project brain in valkey-roadmap

## Context and Problem Statement

ADR 0023 made the brain a derived index that no workstation reaches. The owner made three decisions (#9643). Hosted cluster stores hold the brain. Local agents, agentic services and jobs share, build and keep it. Agents add local memories to it. ADR 0071 keeps the other rules of ADR 0023.

## Decision Drivers

- GitHub holds each roadmap item (ADR 0042) and each person decision (ADR 0047).
- Standard interfaces, no new store, limited RAM.
- No private data in public output. An agent container holds no GitHub credential (ADR 0061) and no store credential.
- Model and agent text is data, not a rule.

## Considered Options

- **`valkey-roadmap` for durable entries, MCP for access**: chosen.
- **mem0, cognee, letta, Graphiti, LightRAG, Apache AGE or Hindsight as a memory layer**: rejected, because each keeps facts that no source rebuilds, has an AGPL or ELv2 licence, or needs RAM.
- **Langfuse, Phoenix, MLflow, DevLake or Backstage as an eval or catalog platform**: rejected, because each needs its own database.
- **CloudNativePG with pgvector as the brain store**: deferred until a query needs revision history or joins, or the RPO must fall below one day.
- **A vector collection for durable entries**: deferred until the eval arm shows a gain from dense search.
- **A store port for workstations**: rejected, because no harness speaks the store protocol, and an ACL checks no content.
- **Write routes in the router API**: rejected, because ADR 0029 keeps that API read-only.
- **The brain role in the existing MCP server**: rejected, because Open WebUI holds the token of that server and its pod holds Argo CD and Grafana tokens and a ClusterRole.
- **Memories as hidden blocks on GitHub or as files in git**: rejected, because public repositories publish them.
- **A brain entry as the binding record of a person decision**: rejected, because agents write the entries and post with the owner account.

## Decision Outcome

Chosen option: "`valkey-roadmap` for durable entries, MCP for access", because it adds no store and every harness speaks MCP.

1. **Classes.** Caches stay in `valkey-devops`. Index entries rebuild from GitHub with no model call, and they and proposals keep a TTL. Durable entries are insights, lessons, memories and decision claims (ADR 0047, Derived insights). They are fields of one hash for each scope, with validity fields and no TTL, and the brain runs own them (ADR 0047 rule 5). Search ranks entries in the process and stores no vector.
2. **Source of truth.** A fact from GitHub or git stays there, and the brain keeps a cited copy. A person decision binds only from its GitHub record. A decision entry is a claim with links. No gate, digest or prompt uses it as a rule, and no brain run retires or merges it. For agent observations, `valkey-roadmap` is the system of record, with AOF, hourly snapshots and a daily copy off the node. The daily row needs a monthly restore test before mode `on`.
3. **Writes.** The endpoint, the job step `publish` and the brain runs propose through one library function. It refuses a secret, an email address, and job text with an injection pattern or an action. Only the brain runs write durable entries, through one function. A repeated write is a no-op, and a failed write is an error to the writer. Byte and count caps and a fill guard keep room for the coordination keys. A record changes only by optional fields, which readers ignore and writers keep. Any other change needs a new key version (ADR 0047 rule 7).
4. **Access.** A separate MCP server Deployment serves the role `brain` on a private host, with its own token and no cluster credential. Each workstation client has its own bearer token. A job reads the digest that the brain runs write for its repository. With no URL or no answer, a read uses the local and checkout tiers.
5. **Scope and privacy.** An entry has one scope: a repository, or the owner in the installation key form of ADR 0022. An insight from items joins the items of one repository only. An agent entry stays private until a review marks it public, and private data keeps it private. One visibility function gives public outputs and callers of a public repository public entries only. A job digest holds no private workstation or owner entry, and job text reaches a digest only after a review. A purge removes an entry from the store.
6. **Upkeep.** CronWorkflows `brain-daily` (repair, accept, review, consolidate, evaluate) and `brain-weekly` (aggregate, curate) share the mutex `brain` and retry exit 75 only. Each change is one transaction with one ids-only log line. A rebuild writes a temporary key and renames it. `SIGTERM` stops a task between two transactions, and each run logs one result line. The USD and output caps stay hard (ADR 0048). Curate files through intake only, from a template of entry ids. No brain run writes a label, a milestone, a release or an ADR file.
7. **ADR 0025 section 2.** Archived OpenSpec Decisions and Rejected alternatives join the docs tier as doc class `decision`. "One fact has one source" holds for facts from git and GitHub, and an agent entry cites its provenance.

### Consequences

- Good, because all agents share one brain that outlives a session.
- Bad, because the brain adds a pod, a monthly restore test and caps to tune.

### Confirmation

`tests/roadmap/test_brain_proposals.py` (secret refusal) and `tests/valkey/test_roadmap_state_acl_contract.py` (store users) confirm it. The tests of durable entries, shared search and the endpoint come with #9691, #9692 and #9693.

## Leaving the Tool

Interface: MCP streamable HTTP, RESP hashes under `roadmap:v1:brain-*` and JSONL from `devops brain export`, with the adapter module `src/devops_cli/roadmap/brain_store.py` (#9691).

Revisit when: the brain hashes reach their byte budget, `valkey-roadmap` refuses a coordination write, or the brain eval arm stays under its band for 2 weeks.

Exit cost: about 1.5 M tokens and 2 agent-days: the adapter module, the role `brain` and the `brain-mcp` Deployment.

## More Information

Design and slices: the OpenSpec design of #9643.

## Status History

2026-12-13: Supersedes ADR 0023 (#9643).

2026-12-20: Durable entries, the caps and the rights table land with the ACL of 7 users (#9691).
