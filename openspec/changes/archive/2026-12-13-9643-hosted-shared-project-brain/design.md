# Design

## Context

**Owner decisions of 2026-12-13 (#9643, tracker #4624):**

- "Brain should live in hosted k8s data/storage services. Brain should be built, used, improved, and maintained by agents. It should be shared by local agents and agentic services and jobs. Update adrs and designs as needed to create a comprehensive implementation."
- "once the brain is integrated, I do want to add functionality for agents to add local memories and insights to the brain"
- "apply best practices and recommended solutions to open questions, iterating on possibilities until arriving at a comprehensive solution"

**State of ADR 0023.** ADR 0023 makes the brain a derived index in two cache tiers. A workstation has the local tier only (ADR 0023 line 48, `src/devops_cli/roadmap/brain_service.py:15-19`). GitHub holds the durable copy of each insight in hidden blocks on a tracker issue (ADR 0023 lines 61 and 67). ADR 0025, ADR 0047 and ADR 0048 amend it, so its next change supersedes it (`docs/adr/README.md:75`). ADR 0047 dropped the hidden blocks and made `valkey-roadmap` the durable home of brain insights (ADR 0047 section Derived insights). The code does not follow either record today:

- `accept_proposals` (`src/devops_cli/roadmap/brain_proposals.py:367`) has no production caller (#9640).
- Every brain key gets the 45-day TTL `CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS` (`src/devops_cli/config/constants.py:3052`).
- `DEFAULT_ROADMAP_BRAIN_MODE` is `plan`, and `run_daily` returns before its first step in plan and records `ok` (`src/devops_cli/roadmap/brain_upkeep.py:732-735`).

**Design method.** A research run on 2026-12-12 read the code, the records, the homelab manifests and the upstream documents of the candidate tools. A design run on 2026-12-12 and 2026-12-13 wrote 3 designs, and 3 judges picked and merged them. Three critique rounds followed. In each round, five lenses (security, SRE, agents, process and simplicity) gave objections, and the next revision answered each one. Revision 4 is final. Its evidence is `origin/main` `2530c7f74` and the homelab clone `dc98f40`. This change folder writes revision 4 with four corrections of 2026-12-13: the record numbers 0071 and 0072, the scope comment on #4679 in place of a close, the lead-time item under #4679, and the record status order of the last commit. Lead corrections of 2026-12-13 changed three more points:

- The job roles of `mcp-server` have a live client: the planning-role connection of Open WebUI (`docs/CLUSTER.md:347`; homelab `k8s/llm/values-open-webui.yaml:94-117`), and ESO copies the token of that server into namespace `llm` (homelab `k8s/llm/store.yaml:50-94`). So the brain endpoint is its own Deployment `brain-mcp` with its own token `roadmap.brain.token` and only brain credentials, and `mcp-server` does not change (decision 6).
- A claim does not hold an item for weeks: the `recover` row releases an `owner/agent` claim after `CONST_ROADMAP_INBOX_CLAIM_DAYS` days with no pull request, Job or branch commit (`docs/ROADMAP_WORKFLOW.md:115`). So no follow-up issue holds the steps after the merge, and no item gets a claim at filing (decision 19).
- A homelab slice that needs a devops-cli release starts with a premise check of the release tag (decision 18).

**Words.** A **scope** is one Service repository or the owner scope. An **entry** is a durable record of class D. A **proposal** is a pending write of class P. **ws-1** is the one workstation client. The **brain server** is the `devops mcp serve --role brain` process of Deployment `brain-mcp`. The **core slices** are S8, S9 and S10 (#9640). They are sequential items: S9 depends on S8, and #9640 depends on S9. A builder may close them in one pull request with one `Closes` line each (ADR 0058, AGENTS.md rule 1). Nothing requires one pull request. S-numbers name the slices of decision 18, which maps each one to its issue.

## Goals / Non-Goals

**Goals:**

- Two records in force replace ADR 0023 before any slice builds on the new decision.
- Local agents (Claude Code, Kilo, Antigravity), the Service jobs and the brain runs share one brain in hosted cluster stores, with no new store and one new Deployment (`brain-mcp`, decision 6).
- Agents build, use, improve and maintain the brain under hard caps, a privacy gate and an agentic review.
- Agents push their local memories and insights to the brain, and each session start pulls a digest.
- A person decision binds only from its GitHub record. No text that an agent or a model wrote becomes a rule.
- Durable entries survive a node loss and a store loss, with a tested restore.
- Each slice except S3b and S24 is on its tracker before this change merges, with its blockers and its order. S3b and S24 are conditional items of tracker #4624 with their conditions, and an agent files each when its conditions hold (decision 19).

**Non-Goals:**

- No code changes in this change. Under `src/`, only comments, docstrings and one setting description (a citation only) change, where they cite ADR 0023.
- No spec delta in this change. Each slice carries the delta of its own capability.
- No change of ADR 0047. Decision 15 states why and what its next change must do.
- No public route to the brain (ADR 0064), no OAuth 2.1, and no per-run token in the agent container (ADR 0061).
- No copy off the site until a cloud target exists (decision 5 of #4742; homelab#343).
- No Monte Carlo forecast of delivery dates (decision 18, item LT).
- No change of `mcp-server`: its job roles, ClusterRole, tokens and Secrets, and the planning-role connection of Open WebUI stay (decision 6). The unused job-client keys `DEVOPS_CLI_MCP_STAGE_TOKEN` and `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN` are out of scope.

## Decisions

### 1. Architecture

```text
local harnesses (Claude Code, Kilo, Antigravity)
  stdio `devops mcp serve`: brain domain = remote client + local checkout tier
     on start: refresh the digest cache files (one read); start one detached push
               (lock: 1 run in 15 min)
     cache: ${XDG_STATE_HOME:-~/.local/state}/devops-cli/brain/<h16 of git common dir>/<harness>.md
  Claude Code SessionStart (startup|resume|clear|compact): print its cache file
  Antigravity SessionStart: injectSteps from its cache file
  Kilo: user-level kilo.jsonc `instructions` names its cache file
        | MCP streamable HTTP + bearer token (keyring `roadmap.brain.token`), one record a call,
        | contract and record schema negotiated
        v
private host brain.<domain> -> kube-system Traefik
  path /brain/mcp; rateLimit on Authorization; global rateLimit on host;
  inFlightReq on Authorization; body 64 KiB
        v
Deployment brain-mcp (ns devops; new in S13; mcp-server image; `--role brain`; port 8001)
  /brain/mcp only: ws-1 token only; Secret devops/brain-mcp holds only brain credentials;
  no ServiceAccount token, no RBAC, no Argo CD or Grafana token
  (mcp-server and its job roles for Open WebUI do not change)
  tools: brain_search, brain_show, brain_list, brain_digest (read)
         brain_add, brain_update, brain_feedback (proposal writes)
  library: gate, caps, fill guard, allowed_visibility(), BM25 rank
  state loop (60 s): gauges for bytes, counts, backlog age, conflicts, modes, last runs
  |-- valkey-roadmap (user brainmcp: reads entries; writes brain-pending-ws*, brain-limits:ws:*)
  |-- Qdrant devops_rag (HS256 JWT devops_rag:r, 2 s limit): docs and decision tiers
  '-- LiteLLM gateway (embedding model only, 3 s limit)

Argo CronWorkflows (mutex brain, user brain):
  brain-daily   20:45 UTC: repair, accept, review, consolidate, evaluate (all scopes);
                job digest for each scope; one result line
  brain-weekly  Sunday 22:30 UTC: aggregate (with the job outcome join), curate; one result line
Stage and runner Jobs (user sweep):
  prepare -> reads roadmap:v1:brain-jobdigest:<repo>; BM25 -> brain-digest.md; exposed ids
  agent   -> writes .brain/proposals.jsonl in the clone (excluded from git)
  wrapper -> validates, moves to /run/roadmap/out/, deletes .brain/ before write_patch
  publish -> library propose (origin job) into brain-pending-job*; wrong flags
homelab: k8up daily copy, restore pod component (monthly test + suspended restore-entries),
         Longhorn, alerts, Ingress, private gitleaks TOML
```

### 2. Data classes, keys and fields

| Class | Keys or place | Store | Lifetime | Writer | Durability or rebuild |
| --- | --- | --- | --- | --- | --- |
| C cache | `valkey:brain:v1` tool facts, issue cache, embedding caches, local tier | valkey-devops, valkey-gateway, process | TTL or LRU | many | from the source |
| S index | `roadmap:v1:brain-item/-tool/-ref`, `brain-sync`, `brain-judged` | valkey-roadmap | 45-day TTL (watermark: one owner) | router (sync), brain runs | repair from GitHub, no model call |
| J job digest | `roadmap:v1:brain-jobdigest:<owner>/<name>` (JSON, at most 200 entries and 64 KiB) | valkey-roadmap | 3-day TTL | repair | repair writes it again each day, in every mode except off |
| P proposal | hashes `roadmap:v1:brain-pending-ws[:<owner>/<name>]`, `brain-pending-job:<owner>/<name>`, `brain-pending-curator[:<owner>/<name>]`; field = proposal id, value = JSON record | valkey-roadmap | field TTL: workstation and curator 45 days, job 7 days | the one library function; the ACL lets each writer reach only its own kind | the client sends it again |
| D durable entry | hash `roadmap:v1:brain-entries:<owner>/<name>`; owner scope `roadmap:v1:brain-entries` (installation form, ADR 0022 section 5); field = entry id, value = JSON record; field `_canary` | valkey-roadmap | no TTL; validity fields; stale for 60 days gives retired; retired is deleted after 30 days | accept, through one writer function | AOF everysec, hourly RDB, Longhorn 2 replicas, daily copy off the node, monthly restore test |
| G deny | hash `roadmap:v1:brain-deny[:<owner>/<name>]` (identifier to rev and reason) | valkey-roadmap | `wrong`, `purged`: no TTL; `tombstone`: 30-day field TTL; `capacity`: 90-day field TTL | accept, purge | as D |
| R rev | hash `roadmap:v1:brain-rev` (one field for each scope, plus `purged_at`) | valkey-roadmap | one owner | accept (once at the end of each scope batch), purge, restore-entries | derived |
| L limits | `roadmap:v1:brain-limits:ws:*`, `roadmap:v1:brain-limits:job:*` | valkey-roadmap | window TTL | library | none needed |
| Docs | `devops_rag` passages; doc class `decision` | Qdrant | per ingest | rag-ingest | git |
| Audit | one ids-only JSON line for each write, accept, review, retire and purge; one result line for each run (with the exposed ids of a job) | Loki 720 h | retention | all | none |

Rules of the keys:

- Every key matches `roadmap:v1:brain-*`, so the key forms of ADR 0022 stay. Each pending kind and each limits prefix ends in its origin class, so an ACL pattern gives each writer its own kind.
- The design has no use hash. Feedback arrives as op proposals, and the exposure of a job goes into its result line.
- Bytes come from `MEMORY USAGE <key> SAMPLES 0` and counts from `HLEN`. Neither can drift.
- The kind `brain-insight` becomes a field of `brain-entries`. S9 counts the live keys first. If the count is above 0, a one-time agent step copies them through the writer function.

**Fields of a durable entry.** The field names follow the Open Memory Protocol (OMP) where OMP has a name. OMP is pre-1.0, so the design takes its names only.

- `schema` (an integer). It grows only when a release adds optional fields. Readers ignore unknown fields, and the writer function keeps them on each rewrite.
- `identifier` (the entry id; it stays the same across revs):
  - a workstation note: h16(client, harness, origin key). The scope is not part of it, so a scope change moves the field in one transaction;
  - a job topic: h16(`jobs`, scope, kind, topic key). The topic key comes from a closed set: `check:<id>`, `test:<node id>`, `tool:<purl>`, `path:<repository path>` or `items:<sorted item numbers>`;
  - a curator entry: h16(`curator`, scope, target entry id).
- `rev`: the sha256 of the normalized body.
- `kind`: insight, lesson, decision, reference or environment.
- `title` and `body` (Markdown; at most 16,384 bytes, or 4,096 bytes for a job variant).
- `scope`, `visibility` (public or private), `gate_private` (the gate result) and `review_state` (pending_review, approved or refused).
- `links`: typed `gh:`, `adr:`, `path:` and `url:` references. A `url:` link of a job entry has `checked: false`.
- `recorded_in` (decisions only): a `path:` link to the docs line that records the decision on GitHub. It is for display only.
- `origin_class`: workstation, job or curator. The library sets it from the caller.
- `provenance`: client, harness, hashed session id and adapter version; for a job, the engine and the run uid of each variant.
- `variants` (job topics only): at most 3 bodies, each with its run uids.
- `created_at`, `updated_at`, `valid_from`, `valid_until`, `invalid_at`, `superseded_by`, `review_by` and `last_confirmed_at`.
- `state`: active, stale, retired or superseded. `conflict_with` and `distinct_from` (entry ids, at most 20 each); only the review sets them. `echo_candidate` (a boolean that push sets).
- No vector field. The embedding caches key a vector on the model and the sha256 of the text (`src/devops_cli/ai/rag/embeddings.py:105-146`), so a model change is a cache miss.

### 3. Source of truth

This rule replaces "the brain never holds the only copy of a fact" (ADR 0023 section 3; ADR 0025 section 2):

1. A fact from GitHub or git stays there. The brain keeps a cited copy (classes C, S, J and Docs), and repair rebuilds it.
2. A person decision binds only from its GitHub record: a docs line, an ADR, AGENTS.md or a skill (ADR 0042, ADR 0047 rule 1, ST1). The docs tier and the checkout tier return that record with its citation.
3. A decision entry in the brain is a claim with links. Each read marks it "claim, not a rule", with its `recorded_in` path when it has one. No gate, alternatives check, digest or prompt uses it as a rule. No brain run retires, supersedes or merges it. Its client can update it or delete its note.
4. S7 records claims on GitHub. A person confirms each claim line by line in the docs pull request (decision 9). After the merge, the routine sends an update that sets `recorded_in`.
5. An agent observation with no other source (an insight, a lesson or a memory) has `valkey-roadmap` as its system of record. ADR 0047, section Derived insights, already sets this for brain insights:
   - AOF everysec and an hourly RDB snapshot;
   - Longhorn with 2 replicas (a homelab patch);
   - the daily k8up copy of the claim to SeaweedFS `backups-devops` at 03:00, with 7 daily snapshots;
   - a monthly restore test.
6. RPO: about 25 h for any write (a dump at most 1 h old in a daily copy). `brain-daily` ends by 22:05 UTC, so a loss before the next 03:00 copy loses at most one daily accept batch. Workstation memories come back through the next push. The job and curator entries of that batch are lost, and recurring lessons come back in later runs.
7. No copy leaves the site. The owner accepts this risk until a cloud target exists (decision 5 of #4742; homelab#343).
8. The mode-on pull request of the daily row cites a passed restore test (decision 9).

### 4. Write path

#### 4.1 One proposal function

`propose` (in `src/devops_cli/roadmap/brain_store.py`, the adapter module of ADR 0072) runs these checks in this order. Each refusal names its rule and never the value.

1. **Caller.** The library sets the origin class and the client:
   - the brain server sets `workstation` and the client of the token (`ws-1`);
   - `publish` sets `job` and the engine;
   - the brain runs set `curator`.
2. **Schema.** One record a call. The body is at most `max_entry_bytes`. A record with a schema above the highest that this release reads gets `refused_schema`.
3. **Rights of the origin class:**

| Origin | Kinds | Scope | Ops | Pending hash (ACL) |
| --- | --- | --- | --- | --- |
| workstation | all | the Service repositories and the owner scope (fixed rights in code for the one client) | add, update, tombstone; feedback ops `stale`, `wrong` and `confirm` on any entry; `confirm` only on its own entries | `brain-pending-ws*` (user brainmcp) |
| job | insight, lesson; a topic key is necessary | the repository of the run only | add; `wrong` flags on ids of its own digest | `brain-pending-job*` (user sweep) |
| curator | all | all | add, update, retire, supersede, merge, publish, approve, confirm, restore; never retire, supersede or merge a decision entry | `brain-pending-curator*` (user brain) |

4. **Gate** (decision 8; S26, before any other write).
5. **Deny list.** An identifier with the reason `wrong` or `purged` answers `retired` or `purged` for each rev. The reason `capacity` refuses the same rev until a new rev or a tombstone. The reason `tombstone` refuses nothing. Only a curator op `restore` passes a deny.
6. **Dedupe.**
   - The proposal id is h16(scope, identifier, rev).
   - The same identifier and rev in any state (pending, active, stale, retired or superseded) answers `known:<state>` with the id. A known rev counts against no cap.
   - A job record with a known topic identifier adds its run uid to the variant with the same rev, or adds a new variant (at most 3 for each topic). It makes no new proposal.
7. **Caps** (hard settings under `roadmap.brain.*`, ADR 0048):
   - rates through `limits` (`RedisStorage`, prefixes `brain-limits:ws` and `brain-limits:job`): workstation 300 proposals a day for each client; job 1 a run and 10 a day for each scope;
   - counts through `HLEN`: workstation pending 1,000 and job pending 100 for each scope; curator 100; entries 2,000 for the owner scope and 1,000 for a repository scope;
   - bytes through `MEMORY USAGE ... SAMPLES 0`, summed in one pipeline over the known hashes (the scopes from `service.repos` plus the owner scope): all entries 11 MiB (owner scope 4 MiB, a repository scope 2 MiB); workstation pending 2 MiB (a scope 1 MiB); job pending 1 MiB (a scope 256 KiB); curator pending 512 KiB; deny 512 KiB; job digests 448 KiB;
   - the total of all brain hashes is at most 16 MiB. Each write enforces it (`refused_cap` with the reason `total`). The sum of the kind budgets is 15.45 MiB.
8. **Fill guard.** `INFO memory` gives used_memory / maxmemory. At 0.70 or more, the answer is `store full`.
9. **Version guard.** The library reads `redis_version` once. Below 9.0 it refuses the durable and pending writes (hash field expiry needs 9.0). A test covers that path.
10. **Write.** `HSETEX <pending hash> FNX EX <ttl> FIELDS 1 <pid> <json>`, then one ids-only log line.
11. **Failure.** A failed write is an error to the writer, never a silent miss. A retry is safe, because the id is a content hash. Each hop has one retry layer (CL2). The design has no local spool (ADR 0023 rejected one). A workstation keeps its local note. A job proposal that `publish` cannot send is lost on purpose: it shows in the run record and in `proposals_total{outcome="unsent"}`.

#### 4.2 Accept (class D)

Accept runs in `brain-daily` for each scope that has pending proposals, the owner scope included. Limits: at most 100 proposals for each scope and 500 in a run, under the mutex `brain`.

Rules first (ADR 0044):

- Run the schema check and the gate again.
- The tool and reference kinds need a link that resolves. Accept resolves `gh:`, `adr:` and `path:` links with the GitHub API and one git/trees read of each repository in a run. `url:` links follow decision 8.
- A job topic is eligible when its variants come from 2 or more distinct runs. Its variants go to the review as one group, and the review writes one entry or refuses. A topic with one run gets the verdict `wait` and stays until its field TTL.
- Every new entry gets `review_state=pending_review`. The review (4.3) approves it.
- Visibility: an entry in the scope of a private repository is always private. Any other entry is public only after the review approves it as public. The security class is always private.
- When a scope is over its count or byte budget, accept retires non-decision entries in this order: `stale`, then `superseded`, then tombstoned, then the oldest `last_confirmed_at`. A capacity retire writes a deny with the reason `capacity`. If no entry qualifies, the proposal gets `refused_cap`.

Write: the one writer function makes one `WATCH`/`MULTI` for each proposal. It does an HSET of the entry field in the scope hash (no TTL) and keeps the unknown fields of the old record. It does an HDEL of the proposal field. A scope change is an HDEL in the old scope hash and an HSET in the new one, in the same transaction. After the batch of a scope, it runs one `HINCRBY brain-rev <scope> 1`.

The ops of curate, consolidate, evaluate and the review arrive as curator proposals, so accept stays the one writer.

**Plan mode.**

- Accept plans each proposal and writes `planned_at`, `planned_verdict` and `planned_support` into the record with `HSETEX ... KEEPTTL`. It plans a proposal again when its rev or its support changes.
- Review, consolidate and evaluate run in plan over the durable entries and the proposals whose planned verdict is accept. They write their verdicts to the run log only, and they review each item once for each rev.
- Repair runs in full, because it writes only derived data: the index, the job digests, `_canary` and the byte metrics. A migration runs as a dry run that logs counts.
- The run records `planned` with work counts and never `ok`.

#### 4.3 Review (agentic, in brain-daily)

The review has the form of `refine.judge` (`docs/roadmap/refine.md:64`): a Pydantic AI agent with a rubric and findings, where a blocker or major finding refuses. It is not a security control (SECURITY.md rule 14). The deterministic gate is the control.

- **Slots** (at most 50 items a run). Each class has its own slots, and unused slots go to the next class:
  1. job topic groups with variants from 2 or more runs: up to 15;
  2. workstation and curator entries that wait for approval (approval opens job digests and decides public): up to 15;
  3. due entries (a past `review_by`; decisions are exempt), and entries with `wrong` flags from 2 distinct job runs: up to 15;
  4. pairs and open conflicts: at least 5.
- **Rubric for approval and public** (the classes of SECURITY.md rule 17): refuse an entry that tells an agent to run a command, change a permission or a credential, send data, or open a URL outside the task. Refuse public for private data from the list of SECURITY.md rule 8, vulnerability detail or personal data. Public needs a private rule file that is not empty (decision 8).
- **Rubric for a job topic group:** "Do these variants state the same lesson, and is it true at the head commit?" The verdict is one merged entry with the agreeing run uids as support, or a refusal.
- **Rubric for a due entry:** "Is it still true at the head commit?" The verdict is `stale`, `retire` or `confirm`. A confirm sets `last_confirmed_at` to now and `review_by` to now plus the interval of the kind.
- **Rubric for a pair:** same need, conflict or different. The label goes into `distinct_from` or `conflict_with` on both entries, so nobody asks the pair again. Consolidate selects the 5 nearest unlabelled pairs by cosine, with no cut. Decision pairs get a label too, with no state change.
- **Rubric for an open conflict of non-decision entries:** "Which entry holds at the head commit?" The verdict is `stale` for the other entry. Until the review resolves it, job digests leave out both entries.
- **Decision conflicts:** digests show the entry with the newer `valid_from` as current and mark the older one "possibly replaced" (for display only). The S7 routine lists the pair for a GitHub record.
- **Model:** a model group of a different family from the writer of the entry, when the provenance names the writer. A private entry goes only to a model group that SECURITY.md rule 13 allows for private repository text. S10 adds brain entries to rule 13, and a person merges it.
- **Output:** verdicts as curator op proposals. In mode `on`, accept applies them in the same run.
- Gauge `devops_cli_brain_review_queue_depth{class}`.

#### 4.4 Purge and restore (agent steps)

An agent submits the `roadmap-brain` WorkflowTemplate with one task:

- `purge <entry> --reason privacy`:
  - deletes the entry field, its pending fields and the other copies of its identifier;
  - rewrites each `brain-jobdigest` key that holds the id;
  - adds the identifier to `brain-deny` with the reason `purged`, and sets the `brain-rev` field `purged_at`, so the brain server reloads at once;
  - runs `BGREWRITEAOF` and waits for `aof_rewrite_scheduled:0`, `aof_rewrite_in_progress:0` and `aof_last_bgrewrite_status:ok`;
  - then runs `BGSAVE SCHEDULE` and waits for `rdb_bgsave_in_progress:0`, `rdb_last_bgsave_status:ok` and a `rdb_last_save_time` later than the purge;
  - writes one ids-only tombstone line. The answers of the brain server carry the purged ids and the scope revs. At the next start, the stdio server deletes each cache file whose rev is older before it writes a new one.
- `restore-entries` (decision 10) runs in homelab, not in this template.

Each task compares 2 options, gets a second-agent review and has no retry (SECURITY.md, section Agent Steps).

Retention after a purge, which SECURITY.md and docs/CLUSTER.md state:

- the live disk: after the rewrite and the snapshot;
- the k8up backups: at most 13 days (keepDaily 7, prune on Sunday); a forget of the snapshots is a separate agent step;
- the Argo artifacts and logs of the brain workflow: the 7-day expiry of `argo-artifacts`;
- the stage and runner run folders: an emptyDir that leaves with the pod;
- the job digests: in the purge task;
- the workstation digest caches: at the next stdio start. A session that starts before that can print the old file once;
- the harness transcripts (Claude Code keeps session transcripts until `cleanupPeriodDays`; Antigravity keeps injected steps): out of reach of a purge;
- traces and logs: they carry no argument and no entry text (a test).

A leaked secret needs a rotation by a person. A retire by client waits until a second client exists or an incident needs it.

#### 4.5 ACL users of valkey-roadmap

`src/devops_cli/k8s/cluster_secrets.py:94-107` holds the users. Key patterns cannot negate, so the design lists each kind. The old kinds are `brain-item`, `brain-tool`, `brain-ref`, `brain-sync`, `brain-events`, `brain-proposal`, `brain-insight`, `brain-judged` and `brain-run`.

S9 replaces each `brain-*` pattern of `agent`, `router` and `sweep` with the old kinds. Old code uses only old kinds, so this follows CF5. A workstation agent pushes the ACL from the branch with `devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the push, before the merge. S28 later drops the old kinds that no reader uses.

| User | Holder | Rights after S9 | Change in S28 |
| --- | --- | --- | --- |
| default | - | off | - |
| brain | brain CronWorkflows, roadmap-brain WorkflowTemplate, homelab restore-entries Job | `~roadmap:v1:brain-*`, `%R~roadmap:pause`, `+@all -@dangerous +info +bgsave +bgrewriteaof` | - |
| brainmcp (new) | brain-mcp | read `brain-entries*`, `brain-deny*`, `brain-rev`, `brain-run*`, `brain-pending-*`, `brain-item*`, `brain-tool*`, `brain-ref*`; write `brain-pending-ws*`, `brain-limits:ws:*`; `+@read +@write +@transaction +@scripting +@connection -@dangerous +info` | - |
| sweep | stage and runner Jobs (prepare, publish) | coordination rights unchanged; read the old kinds, `brain-jobdigest*`, `brain-deny*`; write `brain-pending-job*`, `brain-limits:job:*`; `+info` | drop the old kinds that no reader uses |
| agent | the six WorkflowTemplates that send it (grade-check, roadmap-docs, roadmap-split, roadmap-usage-errors, project-review, roadmap-resolve) | read the old kinds, `%R~roadmap:pause` | `%R~roadmap:pause` only, after a grep shows no brain reader |
| router | roadmap Service | coordination rights; write the old kinds | write only the index kinds that it writes |
| metrics | exporter | unchanged | - |

Tests pin each user. One test checks that no user except `brain` and `brainmcp` matches `roadmap:v1:brain-entries:x`, that `sweep` does not match `brain-pending-ws:x` or `brain-limits:ws:x`, and that `brainmcp` cannot write `brain-pending-job:x`. The design assumes that `MEMORY USAGE` is in `@read`. That is not verified, and S9 pins it against the image.

**The real boundary.** `prepare` and `publish` already hold the App key, which reads every installed private repository. So the boundary of private data in a job is the agent container, which holds no credential (ADR 0061). `sweep` reads the job digests of all repositories. A job digest holds only text from the runs of its own repository and approved public entries. It never holds a private workstation entry or a private owner entry. So `sweep` reads nothing that the App key does not already reach, except approved public text.

### 5. Read path

`brain_search(query, repo, scope, kinds, limit)` runs its tiers in parallel under one deadline. Each tier has its own limit inside the 8 s server budget (CL1):

1. **Index (S):** `brain-item`, `brain-tool` and `brain-ref` (they exist today).
2. **Entries (D):**
   - The server keeps the readable entries in a process cache. On each call it reads `brain-rev` (one HGETALL), and it reloads only the scope hashes whose rev changed. It reloads a scope at most once in 30 s, and at once after `purged_at` changes. The cache holds text only, at most the 11 MiB entries budget.
   - It filters by `allowed_visibility`, `state` and `review_state` before it ranks.
   - Rank: `bm25_scores` of `src/devops_cli/ai/lexical.py:73`. The dense arm stays off (`roadmap.brain.dense: false`) until the S3b arm shows a gain. When it is on, the server embeds at load time through `EmbeddingsEngine` and its caches, and RRF fuses the lists (k=61).
3. **Pending:** only the proposals of the client of the caller, marked `pending`.
4. **Docs:** `devops_rag` with the server-side doc_class and repository filters of #9636. The Qdrant limit is 2 s and the query embedding limit is 3 s (`roadmap.brain.tier_timeout_seconds` and `roadmap.brain.embed_timeout_seconds`, passed to the clients, so the socket stops the call). A settings check refuses a tier limit that is not below `roadmap.brain.server_budget_seconds`.
5. **Decisions:** `devops_rag` doc class `decision`, k=3 (S20).
6. **Checkout:** `git grep` on the client only. The client merges it with the remote result.
7. **Local tier:** the LRU of the last 32 searches. A client uses it only when no URL is set or the endpoint does not answer.

Each hit gives the tier, `entry:<id>`, title, snippet, links, kind, the decision mark (claim, recorded or unrecorded, possibly replaced), visibility, validity, state, review_state and origin_class. The server renders each entry body as a JSON string inside a fenced data block that names its origin, so no body can close the block. A tier that fails is `unavailable` and does not fail the call (ST2, ST3).

Other tools:

- `brain_show(id)` takes `item:<n>`, `entry:<id>` or `proposal:<id>`, with `allowed_visibility` and the own-client rule for pending entries. An unknown id and an unreadable id give the same `not found`.
- `brain_list(scope, client, cursor)` pages readable entries. With `client=self` and the fields `identifier,rev,state`, it also returns the deny records of the client. Push uses it. `devops brain export` writes JSONL with OMP field names (the exit path).
- `brain_digest(repo, harness, max_chars ≤ 8000)` holds the entries of the client (durable or pending) whose provenance names another harness, by kind priority, then by recency. It holds no job or curator entry. For a public session repository it holds only entries with `gate_private` false. Each line carries `entry:<id>`.

**One visibility function.** `allowed_visibility(caller, scope)` lives in the library. The brain server, repair (job digests) and the router digest call it. #9678 adds the repository rule of the index read in `brain_service.py`: a public repository or the task repository of the run (`task_repository()` in `src/devops_cli/ai/rag/scope.py`). `allowed_visibility` reads the same source of repository visibility, so the chunk, index and entry scopes follow one rule.

| Caller | Reads |
| --- | --- |
| workstation token, private session repository or owner scope | its repository plus the owner scope, with private hits labelled |
| workstation token, public session repository | public entries of its repository and of the owner scope; private entries only when the call names a private scope, marked |
| workstation start digest | the entries of the client from other harnesses; for a public session repository only those with `gate_private` false |
| job digest, public repository | approved public entries of the repository and approved public owner entries |
| job digest, private repository | approved entries of its scope of job or curator origin (rule 13 already sends the text of that repository to its prompts), approved public entries of its scope, approved public owner entries; never a private workstation entry, never a private owner entry |
| any public output (issue, pull request, comment, dashboard) | public entries only; #6599 shows titles and counts, no body |

Tests: one unit test for each caller class; a public-repository session gets no private entry by default; a note that only names homelab can become public; a Claude Code note of ws-1 appears in the Kilo and Antigravity digests of ws-1; a body with a fence or a U+E0000-block payload stays inside its data block.

### 6. Access and authentication

**Endpoint.** A new Deployment `brain-mcp` in the namespace `devops` serves the role `brain` and no other role (S13, ADR 0072 item 4). Its manifests are in `k8s/devops/brain-mcp/`.

1. **Why a separate Deployment.** The job roles of `mcp-server` have a live client. `docs/CLUSTER.md:347` says: "The client that uses the server is the planning-role connection of Open WebUI." Homelab `k8s/llm/values-open-webui.yaml:94-117` sets `TOOL_SERVER_CONNECTIONS` to `/planning/mcp`, and homelab `k8s/llm/store.yaml:50-94` copies the token of `mcp-server` (`DEVOPS_CLI_MCP_TOKEN`) into namespace `llm` for Open WebUI. So the one token of `mcp-server` is in two namespaces, and its pod holds Argo CD and Grafana tokens (`k8s/devops/mcp-server/deployment.yaml:92-102`), a ServiceAccount token (`deployment.yaml:41`) and a read-only ClusterRole (`k8s/devops/mcp-server/clusterrole.yaml`). A separate Deployment gives the brain least privilege and its own blast radius.
2. **`mcp-server` does not change.** Its job roles keep serving Open WebUI, with their ClusterRole, tokens and Secrets. S13 changes no manifest and no Secret key of `mcp-server`. The unused job-client keys `DEVOPS_CLI_MCP_STAGE_TOKEN` and `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN` (`k8s/README.md:352-353`) are out of scope.
3. **Command.** `brain-mcp` runs the image of `mcp-server` with `devops mcp serve --transport streamable-http --role brain --allow-remote`, on port 8001, at the path `/brain/mcp`, stateless. The option `--role` is new code: `commands/mcp.py:101-104` serves only `JOB_ROLES` today (`src/devops_cli/ai/mcp/roles.py:27`). With no `--role`, the server serves the job roles as today, so the args of `mcp-server` do not change.
4. **Pod rights.** A ServiceAccount `brain-mcp` with no Role and no RoleBinding, `automountServiceAccountToken: false`, and the label `valkey-client: "true"`. The pod loads no `envFrom` and no Secret other than `devops/brain-mcp`. It holds no Argo CD or Grafana token and no GitHub App key.
5. **Rollout and resources.** 1 replica, RollingUpdate `maxSurge: 1` and `maxUnavailable: 0`, and no PDB (a PDB on 1 replica blocks a drain). Requests 100m CPU and 256Mi, as `mcp-server` requests (`k8s/devops/mcp-server/deployment.yaml:157-161`). S13 measures `container_memory_working_set_bytes` during a reload with the old and the new cache held together at the entries budget. Then it sets the limit to the peak plus 30 %, at most 1Gi.
6. A `/healthz` probe uses no store. The server refuses to start when its client token is missing or shorter than 32 characters (`_MIN_TOKEN_LENGTH`, `src/devops_cli/ai/mcp/remote.py:40`).
7. **Secret.** A new Secret `devops/brain-mcp` holds only brain credentials: the bearer token of ws-1, the `brainmcp` password of `valkey-roadmap`, an HS256 JWT for Qdrant with `devops_rag: r` only (the pattern of ADR 0066, no global read-only key), and a gateway virtual key for the embedding model only, with a small budget. No ESO copy of this Secret goes to another namespace.
8. The role table holds 7 brain tools. The 3 write tools carry a `proposal_write` flag. The `ops` role is still never served over the network.
9. **Check.** `devops k8s mcp-server-check` stays as it is (`src/devops_cli/k8s/mcp_server_check.py:22`, `/planning/mcp`). S13 adds a check of `/brain/mcp` on `brain-mcp`: a new option of the subcommand or a `brain-mcp` target.

**Contract and schema negotiation.** Each answer carries `contract` (an integer) and `max_schema` (the highest record schema that the server reads).

- The server accepts the current and the previous contract.
- A client newer than the server speaks the previous contract and writes records at `max_schema`. A client older than the server prints an upgrade message.
- A record that got `refused_schema` stays in the local quarantine. The client sends it again when `max_schema` changes.
- Proposal records and the job digest JSON follow the same rule: readers ignore unknown fields, and a writer uses a new optional field only in a release at least 1 day and one homelab tag after the release that reads it.
- A test runs a newer client against an older server.

**Token.**

- Each client has its own token (ADR 0072 item 4). The token of ws-1 is the new secret setting `roadmap.brain.token` (keyring). `devops k8s push-secrets` writes it into Secret `devops/brain-mcp` (a new row of S13 in `src/devops_cli/k8s/cluster_secrets.py`). The workstation client reads it from the keyring. It is never `mcp.token`, and no ESO copy of it goes to another namespace. No harness config in git holds a token or a hostname.
- `BearerTokenVerifier` (`src/devops_cli/ai/mcp/remote.py:45-62`) names one fixed client today (`_CLIENT_ID`, `remote.py:42`). S13 gives it a `client_id` argument, so `brain-mcp` names `ws-1` as the client of its token and sets the origin class from it. `brain-mcp` does not hold `mcp.token`, so that token gets 401 on `/brain/mcp`. A second workstation client gets its own token in Secret `devops/brain-mcp` (a revisit trigger).
- Rotation:
  - an agent rotates the token of ws-1 every 90 days with `devops config set roadmap.brain.token --generate --rotate`, then `devops k8s push-secrets --only devops/brain-mcp --rotate`. A read of `/brain/mcp` with the new token passes before the old value goes. The token `mcp.token` of `mcp-server` keeps its own rotation, and this rotation does not touch it;
  - when an agent suspects a leak of `roadmap.brain.token`, it contains the leak: a homelab pull request removes the brain Ingress, and the agent files an item. `mcp-server` and the Open WebUI connection do not change. A person rotates the token (AGENTS.md: only a person rotates an exposed credential).
- A client never retries a 401. OAuth 2.1 waits.

**Perimeter (IN2: a perimeter is not authentication).**

- The product base NetworkPolicies of `brain-mcp` admit no in-cluster client (jobs use the library). Its egress allows valkey-roadmap 6379, Qdrant 6333, the gateway 4000, OTLP 4318 and DNS, and nothing else. The NetworkPolicies of `mcp-server` do not change.
- The homelab overlay (S14):
  - a NetworkPolicy that admits kube-system Traefik to the `brain-mcp` pods on TCP 8001;
  - an Ingress `brain.<domain>` with the path `/brain/mcp` only, to Service `brain-mcp` port 8001;
  - middlewares: a rateLimit keyed on `Authorization` (average 10/s, burst 30); a global rateLimit keyed on the request host (average 20/s, burst 40); inFlightReq 8 keyed on `Authorization`; buffering `maxRequestBodyBytes` 65,536.
- The wildcard tunnel and the Access app need no Cloudflare change. Off the home network, a headless client fails closed, and its message names `cloudflare.access.bypass_ips`.
- Break-glass: `kubectl port-forward -n devops svc/brain-mcp`.

**Workstation client and CF2.**

- The setting `roadmap.brain.url` has no default.
- With no URL, `devops brain status` prints `not configured` and a ready-to-run line `devops config set roadmap.brain.url https://brain.<domain>/brain/mcp`. The command fills in the domain from the setting `k8s.domain`. A person runs the line once on each workstation.
- `devops brain status` also warns when `.data/gitleaks/domain.toml` is missing. An agent step writes it from the private rule file (decision 8).
- The stdio server keeps its tool names. Its brain domain calls the endpoint with the fastmcp `Client` and merges the checkout tier.

**Jobs (ADR 0061 does not change).**

- `prepare`:
  - reads `roadmap:v1:brain-jobdigest:<repo>` with the user `sweep` (one GET);
  - ranks its entries by BM25 against the issue title and body, after kind priority;
  - writes `brain-digest.md` to the run folder: at most 2,000 tokens, each entry in a data block as a JSON string with its `entry:<id>`;
  - writes the exposed entry ids into the run record, so the result line carries them;
  - adds `.brain/` to `.git/info/exclude`;
  - takes at most 5 s, and gives an empty digest on a timeout.
- A standing holdout: 10 % of runs (a hash of the run uid with the salt `brain-holdout`) get no digest, also after the A/B. Their exposure field is empty.
- Job prompts get one brain-first line. They ask the agent to write at most 1 lesson with a topic key, and `wrong: entry:<id>` lines only for ids of its own digest, to `.brain/proposals.jsonl`. No prompt asks for entry ids in committed text.
- Both engines can write a file in the clone. After the agent ends, the wrapper validates the file (at most 1 lesson and 5 wrong flags, 4,096 bytes, a topic key), moves it to `/run/roadmap/out/brain-proposals.jsonl`, and deletes `.brain/` before `write_patch`. A test shows that `write_patch` never includes it.
- `publish` runs the gate and the schema check, calls `propose` (origin job), sends the wrong flags, has a 10 s total budget, never fails the job, and writes the unsent count to the run record.
- The runner (implement) Jobs use the same containers, so S16 covers both.
- A/B: a 50 % hash share with its own salt (`brain-digest`), stratified by engine and reported for each engine. It starts only when the daily row is `on` and the scope holds 50 or more approved entries that its jobs can read. It runs 4 weeks and compares grades (#5164), tokens per success and `repeated_common_info` (#8496) with a paired bootstrap. Then the 10 % holdout measures the lift each month.
- Phase 2 waits: a per-run token for on-demand search, which amends ADR 0061. Trigger: the A/B or the S3b arm shows that the prefetch misses answers.

**Client failure table.**

| State | Read | Write |
| --- | --- | --- |
| No URL set | local and checkout tiers; shared tiers `not configured` | `not configured`; push exits 0 and does nothing |
| Timeout or 5xx | checkout, local tier, stale cached digest; shared tiers `unavailable`; client breaker open 60 s | tool error; push tries again at the next start |
| 401 or 403 | no retry; the message names the token or `cloudflare.access.bypass_ips` | same |
| 413 | - | the record goes to quarantine (a record is at most 16 KiB, so this is a fault) |
| `refused_schema` | - | quarantine; sent again when `max_schema` changes |
| Store down behind the endpoint | docs, decisions, cached entries and checkout answer | `store unavailable` |
| Contract mismatch | the contract of the older side, or an upgrade message | same |

**Timeouts** (the inner limit fires first):

| Step | Limit |
| --- | --- |
| Valkey connect / command | 0.25 s / 2 s (breaker open 60 s) |
| Qdrant search of one tier | 2 s |
| Query embedding | 3 s |
| Brain server budget | 8 s |
| Workstation client call | 10 s |
| Claude Code SessionStart digest hook | 3 s (reads a file) |
| Antigravity digest hook | 5 s |
| Memory push | 50 s total, detached from any hook |
| prepare digest | 5 s total |
| publish brain write | 10 s total |

### 7. Memory push and pull

| Harness | Store | Adapter | Push trigger | Pull |
| --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/projects/<project>/memory/*.md` | yes; skips `MEMORY.md`, `hub-*.md` and notes that cite `entry:<id>` | stdio server start | the SessionStart hook prints its cache file; MCP |
| Kilo | `<data>/memory/<slug>/{project,environment,corrections}.md` (`key :: value`) | yes: project to insight, environment to environment, corrections to lesson | stdio server start | the user-level `kilo.jsonc` `instructions` names its cache file; MCP |
| Antigravity | no store | none | the stdio server start pushes the other adapters | `.agents/hooks.json` SessionStart `injectSteps` from its cache file |
| Gemini CLI | none here; Antigravity replaced it on 2026-06-18 | dropped | - | - |
| Codex | `memories_v2` (off by default; the format is not verified) | waits | - | MCP when configured |
| Service jobs | run folder | file contract | publish | prepare digest |

`devops brain memory push [--dry-run]`:

- **Trigger.** When `devops mcp serve --transport stdio` starts and `roadmap.brain.url` is set, it starts one detached push (lock: 1 run in 15 minutes).
- **Stateless compare.** Push calls `brain_list(client=self, fields=identifier,rev,state)` once and compares the result with the local notes:
  - it sends a new identifier or a new rev (one record a call);
  - it does not send an identifier with a known rev in any state, or a rev in a `capacity` deny;
  - it sends a tombstone for an identifier of the client that no local note holds. It refuses a push whose tombstones are more than 10 % of the entries of the client.
  So a lost state file or a store restore needs no special path: the next push sends what the server does not have.
- **Kind rule.** An owner-decision marker (`owner YYYY-MM-DD`) or tool picks give `decision`. feedback gives `lesson`, project gives `insight`, and reference gives `reference`.
- **`type: user` notes** go through the gate and the kind rule. A note with an owner-decision marker or tool picks goes as kind decision, in the owner scope, private. A note with personal profile data stays local.
- **Validity rule.** `valid_from` is the `modified` time. `review_by`: insight and environment at modified + 60 days, reference and lesson at + 90 days, decision none. A body with a dated state phrase ("measured", "rate-limited", "as of" with a date) gets modified + 30 days.
- **Scope rule.** A note that names 2 or more owned repositories, or a rule for all repositories, goes to the owner scope. Other notes go to the repository of the project folder. A repository name does not make a note private.
- **Echo flag.** Push sends a note whose text is near an entry that the digests of this client served in the last 30 days (token-set Jaccard) with `echo_candidate: true`. The review sees the flag. Push skips nothing on a guessed cut (ADR 0044 rule 4).
- **Local gate** before any request: the S26 gate with the local settings and the private rule file, then one `gitleaks dir` pass over the batch with `.gitleaks.toml` and the private TOML. A refused note goes to `quarantine.jsonl` in the devops-cli state folder with its rule label, never into a log line or a request.
- **Answers** carry the identifiers of the client whose entries are stale, superseded, or retired for `wrong`, `purged` or `capacity`. The digest header lists their note names with "fix or delete this local note".
- **Decision count.** Push counts the decision entries of the client with no `recorded_in`. `devops brain status` and the digest header print the count and the routine to run (S7).
- `--dry-run` makes no request. It prints the plan, the quarantine and the scope of each note.
- **Backfill.** After S14 is live, a workstation agent backs up the notes and runs the first push: about 269 notes under the 300 cap. They stay pending until the daily row is `on`. Only the client sees them, marked `pending`.

**Pull.**

- At each stdio start (also when the lock skips the push), the server refreshes one cache file for each harness through `brain_digest(harness=...)`. The path is `${XDG_STATE_HOME:-~/.local/state}/devops-cli/brain/<h16 of the absolute git common dir>/<harness>.md`, so the main checkout and all its worktrees share it. The first line of each file holds the scope revs.
- The Claude Code hook (matcher `startup|resume|clear|compact`) runs one shell line. The line resolves the path with `git rev-parse --path-format=absolute --git-common-dir` and prints at most 8,000 characters of the file. It makes no network call, and it exits 0 when no file exists.
- The Antigravity hook does the same and returns `injectSteps`.
- Kilo: `devops brain hooks install --harness kilo` adds one `instructions` entry with the absolute cache path to the user-level Kilo config, after a backup (AGENTS.md rule 12). Stage jobs run Kilo with isolated XDG folders (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:85-88`), so they never read it. The project `kilo.jsonc` does not change. Kilo behavior with an empty file is not verified. S18 tests it, and the server writes an empty file when no URL is set.
- Header lines:
  - `hydrate_tool_domain("brain")` gives the brain tools;
  - `A decision entry is a claim. A person decision binds only from its GitHub record. Do not post or write a record yourself. Unrecorded decision claims: <n>; run <routine>.`;
  - `Fix or delete these local notes: <note names and reasons>`;
  - `Do not save a fact from this digest as a memory note.`
- No pulled entry goes into a native memory folder. MEMORY.md is at 158 of 200 lines.
- The devcontainer spec changes from one SessionStart hook to two: the git hooks and the brain digest.

### 8. Privacy

- **One gate function (S26).** It merges before any brain write path and before S7. `devops brain gate --stdin` prints rule labels with no value and makes no request.
- **Refusals (all origins):**
  - a secret: `find_secret` / `redact_text`;
  - the exact value of each secret environment variable of the calling process (`publish` holds the App key and the `sweep` password; `brain-mcp` holds the `brainmcp` password, the token of ws-1, the Qdrant JWT and the gateway key);
  - a high-entropy token: a run of 32 or more characters of `[A-Za-z0-9_+/=-]` that is not pure hex, with a Shannon entropy of 4.5 bits a character or more (a `token_urlsafe(32)` value passes this bar, and a commit SHA does not);
  - an email address.
- **Injection** (`scan_injection_text`, `src/devops_cli/security/prompt_injection.py:241`): a finding refuses a job record. For a workstation or curator entry, a finding sets a mark. The entry then stays out of every digest and appears only in an explicit search.
- **Action text** (a fenced shell block, a line that starts with `$ `, a URL host outside `roadmap.brain.url_hosts`, `<!`): it refuses a job record. For another origin it marks the entry, and a marked entry never enters a job digest.
- **Private findings** set `gate_private` and `visibility=private`:
  - `mask_private_hosts`;
  - the rules of the private gitleaks TOML (below);
  - the device-path and local-network-name rules of `.gitleaks.toml` (packaged as data and compiled with Python `re`; a test compiles every rule and checks its examples);
  - the addresses of `cloudflare.access.bypass_ips`;
  - for a job record, any public IP literal outside the documentation ranges;
  - a source URL of a private repository.
- **Private rule file.** S14 generates one private gitleaks TOML from the homelab inventory: the configured domains, node names, storage and device paths, and the namespaces of private services, with a drift check in homelab CI. The homelab ConfigMap mounts it for the brain server (`roadmap.brain.private_rules_path`). An agent step writes the same content to `.data/gitleaks/domain.toml` on the workstation. The gate refuses public promotion while the file is missing or empty.
- **Security class.** GHSA- or CVE- ids, the words advisory, vulnerability, exploit or bypass, and notes linked from the security hub. The class is always private. It never enters the digest of another repository, never goes to the review for public, and S7 never files it through public intake (SECURITY.md:172-173).
- **Default.** Each entry is `pending_review` and private until the review approves it as public. A repository name alone does not make an entry private.
- Private entries never enter a public issue, comment or pull request that the brain writes, a public-repository digest, a dashboard body, or a prompt to a model group that rule 13 does not allow.
- **Workstation sessions.** A workstation agent can read private entries when a call names a private scope, as it can read private files on disk today. The guards are AGENTS.md rule 10, the gitleaks hook with the private TOML, the public-only default reads of a public session repository, and the rules of the start digest. The design does not claim more.
- **Stored prompt injection.** Job and curator entries never enter a workstation start digest. Each body is a JSON string in a data block. Curate builds each intake item from a fixed template of entry ids and counts, never from entry body text, and it neutralizes `<!` as refine does. S10 updates SECURITY.md rule 14 ("The risk that stays") and rule 17 to name brain entries, the review and the curator.
- **Link checks.** Accept never fetches a `url:` link of a job entry (`checked: false`). For other origins, accept checks a `url:` link through `devops_cli.http.entry` at the public level: HEAD only, no body, no redirect to another host, and hosts only from `roadmap.brain.url_hosts`. A test covers each refusal.
- The brain server logs the tool, the client, the outcome and the duration, and no argument value or entry text. Spans carry no argument or entry text (a test). No tool parameter takes a secret or a URL (SECURITY.md rules 11 and 12).
- Qdrant holds no entry text and no entry vector.

### 9. Upkeep: build, use, improve, maintain

**Runs.** CronWorkflows with the mutex `brain`. `retryStrategy` retries exit 75 only. Each change is one transaction. SIGTERM stops a task between two transactions. Each run writes one result line (job names `brain_daily` and `brain_weekly` in `job_result.py`, outcomes `applied`, `planned` and `failed`, work counts as fields), so `devops roadmap eval grades` and grade-check cover the brain runs.

| Run | Schedule | Tasks, in order | Hard bounds (ADR 0048) |
| --- | --- | --- | --- |
| brain-daily (exists; moves from 02:30 to 20:45 UTC; one `--repo` becomes `--all-scopes`) | 20:45 UTC daily | repair (S from GitHub for each Service repository; job digests for each scope; `_canary`; migrations; delete entries retired 30 or more days ago; retire entries stale for 60 days; byte metrics), accept, review (50 slots), consolidate (embeds entries at run time through the nearest.py pattern; the 5 nearest unlabelled pairs go to the review), evaluate (citation checks, stale marks, due entries, job wrong flags) | 0.10 USD a run; 500 accepts; 100 for each scope; at most 100 GitHub reads a run; deadline 3000 s |
| brain-weekly (#4693, new manifest) | Sunday 22:30 UTC | aggregate (6 signals, grades, attempt evaluations, the job outcome join), curate (ACE-style small edits) | 0.50 USD a run; 5 area checks, 2 proposals and 2 insight issues a week |

- **Schedule margin.** The steward holders before 20:45 are resolve at 20:15 (deadline 3600 s, so it ends by 21:15) and split at 18:30 (it ends by 19:20). So brain-daily starts by 21:15 and ends by 22:05 at the latest, about 5 h before the 03:00 copy. brain-weekly starts after the daily run on Sunday and before resolve at 00:15. If the semaphore wait counts in the deadline (not verified), the runs end earlier.
- Each task has a time budget as a setting under the run deadline. Each model task has a USD sub-cap under the run ceiling. If the ceiling stops a run, the tasks after it record `skipped_budget`.

**Hygiene in the daily rules path (no model):**

- A past `valid_until`, a cited issue closed as not planned, a superseded cited ADR or a missing cited path sets `state=stale` (a curator op).
- One `wrong` or `stale` feedback from the workstation client on a non-decision entry sets `state=stale`. A curator `restore` or a later `confirm` reverses it.
- Two `wrong` flags from distinct job runs on one entry send it to review slot 3. A job flag never sets a state.
- A stale entry leaves the digests, and search shows it marked. After 60 days stale with no restore, it is retired.
- A tombstone sets `retired` with the deny reason `tombstone`.
- Decision entries can become `stale` for a missing cited path. No run retires, supersedes or merges them.

**Curate (ACE-style, S19).**

- It reflects on outcomes and makes small edits: retire, supersede and merge proposals for non-decision entries.
- The job outcome join: aggregate reads the result lines (with exposed ids) and the outcomes that the grade report computes (`src/devops_cli/roadmap/job_grade_report.py:1-5`). It lists each entry whose exposed runs fail more than the scope baseline. Until a cut is fitted on labelled halves (ADR 0044 rule 4), the list only sends entries to review slot 3 and to a metric.
- It files at most 2 intake proposals a week for prompt, skill, check or doc edits, and at most 2 insight issues a week, each from a template of entry ids and counts.
- It writes one alert rule for each "Revisit when:" line of a tool record that names a measured signal (S19 writes them as data). The weekly routine lists the other lines.
- In plan, curate writes its planned items to the run log. The S7 weekly routine reads them and files them through `devops roadmap intake`, under the hard caps and the intake judge. So improvement starts before the weekly row reaches 30 plan runs, and the filed items give the plan log real outcomes.

**Unrecorded decisions (S7).** S7 runs once for the backlog after the gate exists. Then it is a weekly routine in `docs/ROUTINE_TASKS.md`. Push prints the count of unrecorded decision claims in `devops brain status` and the digest header.

- Each S7 docs item holds at most 5 decision claims. Each claim is on its own checklist line: "Claimed by an agent memory note of YYYY-MM-DD. No GitHub record. The person who merges confirms or removes this line."
- The merged docs text has a fixed form: `Owner decision YYYY-MM-DD (#<item>): "<quote>"`, with the quote of the owner statement word for word.
- After the merge, the routine sends an update that sets `recorded_in` of each confirmed claim.
- S7 never files the security class. Private claims stay unrecorded in the brain. A homelab doc line can hold them, and homelab agents read them there.
- The routine also lists the open decision conflicts and the curate plan items.
- The routine also reads the section "Conditional items (not filed)" of tracker #4624. It posts the weekly count of plan runs of each row in one comment on #4624, and it files S24 or S3b when its conditions hold (decision 19).

**Modes (ADR 0048: one mode for each row).**

- The daily row `roadmap.brain.mode`: off stops it; plan runs repair in full and plans accept, review, consolidate and evaluate (decision 4.2); on lets accept apply the plan. Accept is the one writer of durable entries, so this one mode gates each effect of the daily row.
- The weekly row (#4693) has its own mode.
- The gauge `devops_cli_brain_task_mode{task,mode}` is primed at start. `planned` sets the last-run timestamp.
- An agent opens the mode-on pull request (S24) of a row with this evidence (ADR 0048:48):
  - 30 or more plan runs with result lines;
  - a sample of 30 or more first-time planned decisions across accept and review verdicts, kind and origin class, graded by the agent; a second agent of another model family checks the grades; the body states p and the Wilson interval at band 80;
  - for the daily row: the PromQL result that `kube_cronjob_status_last_successful_time` of the valkey-roadmap restore test is younger than 35 days.
- The merge of a person in the product base ConfigMap sets the mode. S29 makes the settings load refuse a `roadmap.<row>.mode` key from the `DEVOPS_CLI_CONFIG_OVERRIDE` layer (`override_config_path`, `src/devops_cli/config/settings.py:3359`, has no key check today), so a homelab override cannot set it.
- Consequence: jobs and other clients see durable entries only after the daily row is `on`, about 5 to 6 weeks after S10 merges. Until then, each client sees its own pending entries.

**Decision points.** S8 deletes `brain.merge_same_need` and `brain.entry_quality`: their registry rows, modules, cuts files and catalogue entries. Neither has a production caller (`git grep -nE 'merge_ask_fn=|quality_ask_fn=' -- src` gives 0 lines). The review is the one judge of entries. `brain.reference_relevance` stays.

**Agent steps** (SECURITY.md Agent Steps rows, in the slice that builds each step):

| Step | Command | Limit | Review | Retry |
| --- | --- | --- | --- | --- |
| memory push | `devops brain memory push` | 300 proposals a day for each client; 1 record a call; tombstones at most 10 % | accept rules and the review task | 1 |
| accept, review | `devops roadmap brain daily` | 500 a run; count and byte budgets; 50 reviews; 0.10 USD | the review is the second agent for entry text | 1 |
| curate | `devops roadmap brain weekly` | 0.50 USD; 2 + 2 items | intake agentic judge on each item; second-agent comment | 1 |
| purge | WorkflowTemplate task | one entry | 2 options compared; second agent | 0 |
| restore entries | homelab suspended CronJob | one snapshot | 2 options compared; second agent | 0 |
| ACL and token push | `devops k8s push-secrets --only devops/valkey-roadmap-auth` (S9, S28) or `--only devops/brain-mcp` (S13), each with `--plan` first, then the push | one Secret | a second agent reads the plan | 1 |
| token rotation of `roadmap.brain.token` (schedule only) | `devops config set roadmap.brain.token --generate --rotate`, then `devops k8s push-secrets --only devops/brain-mcp --rotate` (restarts `brain-mcp` only) | every 90 days | a second agent checks a read of `/brain/mcp` on `brain-mcp` with the new token | 1 |
| leak containment of `roadmap.brain.token` | homelab pull request that removes the brain Ingress to `brain-mcp`; an item for the person who rotates the token; `mcp-server` does not change | one change | second agent | 0 |
| restore test | homelab CronJob | emptyDir only | second agent on the first run | 1 |
| decision routine (S7) | `devops roadmap intake` | 5 claims an item, 2 items a day | a second agent checks coverage and the drafts | 1 |

**Evaluate the brain.**

- S3a (now): about 25 queries whose answers are ADR rules and docs, scored with pytrec_eval nDCG@10 and recall@20 on the served path, with a paired bootstrap.
- S3b (after the daily row is on, a scope holds 50 approved entries, and S20 is live): about 25 queries whose answers are entries and archived decisions. Qrels name stable identifiers. Evaluate follows `superseded_by` and merges, rewrites the qrels and logs the ones that it drops. The band is fitted again when more than 10 % of the qrels change.
- The arms gate the dense arm, near-duplicate collapse, grouping, the k of the decision tier and #4972.
- The job A/B and the standing holdout (decision 6).

### 10. Durability and restore

**Backup.**

- Product base `valkey.conf` (S4): add `save 3600 1` and `stop-writes-on-bgsave-error no`. Valkey writes `dump.rdb` under a temporary name and renames it, so the 03:00 copy holds a consistent dump at most 1 h old. A failed snapshot fork never refuses a coordination write. Valkey runs one fork child at a time, so the snapshot fork shares the headroom of the AOF rewrite. S6 records the peak against the 256Mi limit.
- No end-of-run snapshot: brain-daily ends about 5 h before the copy.
- **Downgrade.** After S9, the AOF holds `HSETEX` and the RDB holds field TTLs, so a Valkey below 9.0 cannot load them. docs/CLUSTER.md states that a rollback below 9.0 after S9 needs a restore. The library version guard (decision 4.1) refuses durable writes below 9.0. The restore pods use the production image digest.

**First drill (S5, homelab, one time, on the AOF copy that exists today).**

1. An agent restores `appendonlydir` from the latest snapshot into a scratch claim in the namespace `devops`, marked `k8up.io/backup: "false"`.
2. A throwaway Valkey with its own labels and the production `valkey.conf` loads the AOF.
3. It compares the sentinel and the key counts with `redis_db_keys{namespace="devops"}` at the snapshot time in Prometheus, and records the RTO.
4. It deletes the scratch objects. A second agent reviews the drill. This closes the drill that homelab#1044 left open (SRE9).

**Restore pod (S6, homelab only, one kustomize component).**

- A read-only S3 identity and S3 policy for `backups-devops` (GetObject and ListBucket only) and a Secret for it. A check shows that the identity cannot delete an object. The k8up repository Secret has `s3:*` on `backups-devops` (homelab `k8s/object-store/writers.yaml:398-401` on `main`), so the restore pod does not use it.
- An init container with the k8up restic image runs `restic --no-lock restore latest --host devops --path /data/valkey-data-roadmap --target /restore` into an emptyDir with a `sizeLimit`. The path is not verified; S6 reads it from `restic snapshots`.
- An init container `wait-for-object-store`, and an egress NetworkPolicy from the pod to object-store 8333. A Job pod gets no such path today (`k8s/devops/networkpolicy.yaml:116-123`).
- A container with the production Valkey image digest starts `valkey-server --appendonly no` on loopback with `dump.rdb`, with a 256Mi memory limit.
- **Monthly test** (a CronJob that uses the component; valkey-roadmap is one source of homelab#1029): it checks the sentinel key, the `_canary` field of the owner-scope entries hash (at most 2 days older than the snapshot), and that each `brain-entries*` hash loads. After the release that writes `_canary`, a missing canary fails the test. Metric `kube_cronjob_status_last_successful_time`; alert `BackupRestoreTestStale` after 35 days. A pod cannot mount a claim that it creates, so restic into an emptyDir replaces a k8up Restore. homelab#1029 records the difference.
- **restore-entries** (S6b, a suspended CronJob that uses the component): one more container runs `devops roadmap brain restore-entries --from` with the URL of the scratch Valkey on the loopback port 6379, and with the `brain` password of Secret `valkey-roadmap-auth`. An agent runs it with `kubectl create job --from=cronjob/...`.

**restore-entries** (S11, the command in devops-cli):

- It reads each `brain-entries*` and `brain-deny*` hash of the snapshot with HGETALL.
- It deletes the live entry fields that the snapshot does not hold.
- It writes each entry through the one writer function, and it sets the scope revs once at the end.
- It uses no dangerous command and touches no coordination key.
- Tests against a scratch Valkey: the live entry fields equal the snapshot fields after a restore, and the revs changed.

**Restore of the store** (a docs/CLUSTER.md runbook of agent steps). A restore never brings back coordination keys, because a dump can be about 25 h old and would bring back a stale sentinel and a stale or missing halt.

1. If the volume is lost, Argo CD creates an empty claim on the next sync. If the data is corrupt but the volume exists, a homelab commit turns off automated sync of the devops Application. Then an agent deletes the claim, and a second commit turns sync on again. Argo CD selfHeal would undo a manual change.
2. The store starts empty. The sentinel is missing, so every coordination call fails closed (ADR 0047 rule 8).
3. Run restore-entries (S6b) at once. The brain code reads no sentinel, so brain reads and writes work again.
4. Run the existing "A missing sentinel" procedure (`docs/CLUSTER.md:370`) with its lost-halt check, plus `max_over_time(devops_cli_service_halted[26h])` from Prometheus. If either check finds a halt, the sentinel write waits for the person who clears it.
5. The owner names the sentinel write (`docs/CLUSTER.md:370`), and an agent runs `devops k8s valkey-roadmap-check --init-sentinel`.
6. Clients fill their memories again with their next push.

For logical damage of brain data only, run restore-entries alone.

**Targets.**

- RPO: about 25 h for any write; at most one daily accept batch of durable entries.
- RTO of brain reads and writes: agent steps only, target 1 h, measured in the drill.
- RTO of roadmap rounds: bounded by the sentinel decision of the owner.

**Catalog.** Split valkey-roadmap out of `devops-jobs` into its own homelab catalog service with `data_class = "owned"` (SRE1, Table 3, SRE9). The K8up check of the homelab README lists the devops Schedule.

### 11. Observability and SLOs

Metrics (`devops_cli_brain_*`; the existing ones stay, except `undurable_entries`):

- From the brain server state loop (every 60 s, continuous series): `entries{kind,state,visibility,origin,review_state}`, `hash_bytes{kind}` and `hash_bytes_total` (from `MEMORY USAGE`), `pending{origin}`, `proposal_oldest_age_seconds{origin}`, `conflicts_open{kind}`, `review_queue_depth{class}`, `task_mode{task,mode}`, `task_last_success_timestamp_seconds{task}` (from the `brain-run` records).
- Counters: `proposals_total{outcome=accepted|planned|known|support|retired|refused_secret|refused_email|refused_injection|refused_action|refused_cap|refused_full|refused_schema|unsent}`, `review_total{class,verdict}`, `mcp_requests_total{tool,outcome=ok|degraded|unavailable|error|refused}`, `mcp_request_duration_seconds{tool}`, `client_calls_total{outcome}`, `tier_unavailable_total{tier}`, `memory_push_total{harness,outcome}`, `feedback_total{op}`, `job_exposed_total`, `job_wrong_flags_total`.
- From the batch runs: `task_runs_total{task,result=ok|planned|skipped_budget|tempfail|error}` with work counts, and the batch `task_last_success_timestamp_seconds`.

Logs: one ids-only JSON line for each write, accept, review, retire, purge and curate decision, and one result line for each run, kept 720 h in Loki. Traces: one span for each tool call and a child span for each tier, with no argument or entry text.

Dashboard `project-brain.json` in the SRE template style, one unit for each panel: entries by kind and state; hash bytes against the budgets; proposals by outcome; endpoint rate, errors and p95; degraded searches; task results; review queue depth; open conflicts; restore-test age; the eval bands. The generic devops-sre-service dashboard covers the brain server as a workload.

Alerts, each owned by one slice. A command flushes metrics at exit and each 60 s while it runs (`docs/TELEMETRY.md:12-17`), so a gauge of a batch pod exists about 5 minutes a day.

- **S10**, in forms that are safe for a series of a batch pod (no `for:` longer than the series lives):
  - BrainTaskLate (rewritten): `time() - max by (task) (max_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[30h])) > 93600`, `or` an `absent_over_time(...[30h])` rule for each task; `planned` sets the timestamp. Today the rule reads a bare gauge with `for: 10m` (`k8s/devops/monitoring/prometheus-rules-values.yaml:1163-1166`), so it cannot fire. S10 records this defect in its item.
  - BrainCapRefusals: `increase(devops_cli_brain_proposals_total{outcome="refused_cap"}[1d]) > 0`, in any mode.
  - BrainUndurable goes (an S8 code deletion).
  - promtool cases feed one sample a day: a plan run keeps BrainTaskLate quiet, and a missing run for 27 h fires it.
- **S13**, on the continuous series of `brain-mcp`:
  - BrainMcpDown: no ready pod of Deployment `brain-mcp` for 5 m (kube-state-metrics). McpServerUnavailable (`k8s/devops/monitoring/prometheus-rules-values.yaml:565-577`) keeps watching `mcp-server`.
  - BrainBytesNearBudget: `hash_bytes_total` over 80 % of 16 MiB for 15 m.
  - BrainProposalBacklog (ticket): the oldest workstation or curator proposal is older than 3 d while the daily row is `on`.
  - BrainConflictsGrowing (ticket): `min_over_time(conflicts_open[1d]) > max_over_time(conflicts_open[1d] offset 14d)`.
  - BrainSearchDegraded: over 20 % of searches `degraded` or `unavailable` for 1 h, with at least 20 searches in the window.
- **S19:** the weekly alerts of #4693 and the Revisit-when rules.
- Existing: ValkeyMemoryNearBound and WorkloadBackupMissing. Homelab: BackupRestoreTestStale (homelab#1029).

**SLOs.** The Sloth spec `k8s/devops/monitoring/slos/brain-mcp.yaml` is in devops-cli (S13), with the service `brain-mcp`. Homelab holds overrides only. The window is 28 days.

- **Availability** of reads. Valid events: `mcp_requests_total` of `brain_search`, `brain_show`, `brain_list` and `brain_digest`. Bad events: the outcome `unavailable` or `error` (an MCP tool error arrives as HTTP 200, so the server counter is the source), plus `traefik_service_requests_total` with code 502 or 504 for Service `brain-mcp` (requests that did not reach the pod). `degraded` (a tier is missing) and `refused` are good events. Candidates are 99.0 % and 99.5 %. An agent compares them on the first 28 days.
- **Volume.** One workstation client makes few reads an hour, so most 1 h windows hold fewer than 20 events (`docs/guidelines/sre.md:55`). The spec turns off the page rows and keeps the ticket rows, and its comment says so. When no `brain-mcp` pod is ready, Traefik gives a 404 with no brain series. BrainMcpDown covers that time, as the SLO 5 Service rule does today.
- **Latency:** read calls under 2 s. Candidates are 95 % and 99 %.
- Accept freshness is a ticket alert (BrainProposalBacklog), not an SLO, until the plan backlog has drained.
- Durability: `BackupRestoreTestStale` (an alert).

### 12. Resource budget

Decisions 4, 6, 7 and 9 give the bounds of each part. This list adds the resource facts.

- **Brain server:** one new Deployment `brain-mcp` (decision 6): +100m CPU and +256Mi memory requested, and a limit of the measured peak plus 30 %, at most 1Gi. `mcp-server` keeps its requests. The old and the new cache at the entries budget take about 80 MB in Python together (11 MiB of text). A RollingUpdate surge of `brain-mcp` adds 256Mi for a short time. The state loop reads about 50 brain keys each minute.
- **valkey-roadmap (limits do not change):** 20m/64Mi request, 256Mi limit, maxmemory 128mb noeviction. No counter keys and no use hash. Plan-period sizing: the workstation backfill of about 269 records of about 2.4 KB (about 650 KB, split between the owner scope and devops-cli) plus about 5 a day for 45 days stays under the workstation budgets. Jobs at 10 a day for each scope with a 7-day field TTL stay under 70 fields for each scope. `dump.rdb` is a few MB on the 2Gi Longhorn claim (2 replicas).
- **Qdrant:** no new collection. The decision doc class adds about 4,400 passages to `devops_rag` (an estimate of tens of MB inside the 3Gi limit). S20 measures it.
- **Backups:** the daily copy of the claim now includes `dump.rdb`. 7 dailies stay inside the 5Gi `backups-devops` quota. The restore-test pod runs for minutes. The suspended restore-entries Job uses no resources until an agent runs it.
- **Runs:** brain-daily keeps its pod. One brain-weekly pod a week (about 100m/256Mi, under 20 minutes).
- **Embeddings:** no stored vectors, and no new GPU or VRAM. Query embeddings for the docs tier are cached in valkey-gateway.
- **Jobs:** no new Secret key in the prepare or publish container.
- **Workstation:** the gitleaks batch over all notes takes under 10 s (an estimate).

### 13. Failure modes

| Failure | Effect | Handling |
| --- | --- | --- |
| valkey-roadmap down | index, entries and pending tiers unavailable | docs, decisions, cached entries and checkout answer; writes give a tool error; push tries again; brain tasks exit 75 and Argo retries; coordination keys fail closed (existing) |
| valkey-roadmap near maxmemory | coordination writes at risk | 16 MiB total enforced at write; fill guard at 70 %; ValkeyMemoryNearBound at 80 %; capacity retirement; revisit trigger: a dedicated Valkey |
| Snapshot fork fails | no new dump.rdb | `stop-writes-on-bgsave-error no`; WorkloadBackupMissing and the monthly test show a stale dump |
| Qdrant or gateway slow | docs and decision tiers late | 2 s and 3 s socket limits inside the 8 s budget; BM25 entries, index and checkout answer |
| `brain-mcp` down | no shared read or write for workstations | jobs and the Open WebUI tools of `mcp-server` unaffected (a separate Deployment); local tier and stale digest; break-glass; BrainMcpDown |
| `roadmap.brain.token` suspected leaked | unwanted brain proposals or reads; no cluster right, because the `brain-mcp` pod holds no ServiceAccount token, no Argo CD or Grafana token and no App key | proposals are pending and only the client sees them; caps and rate limits; an agent contains (removes the brain Ingress) and files an item; a person rotates; purge |
| `mcp.token` leaked (Open WebUI holds a copy in namespace `llm`) | job-role reads on `mcp-server` | `brain-mcp` does not hold `mcp.token`, so the token gets 401 on `/brain/mcp`; no brain entry is exposed; the existing rotation of `mcp.token` |
| Poisoned job text | guidance from an injected page | gate: injection scanner, action text, exact secrets; topic variants from 2 runs; review of the group; never in a workstation start digest; JSON-string data block |
| Secret with no prefix in a note | leak | exact-value and entropy rules refuse it; local gitleaks batch |
| Invented owner rule in a note | a false rule | decision entries are claims and never rules; S7 records a claim only after a person confirms its line |
| Agent changes the override config | modes on with no person | S29: the override layer cannot set a row mode |
| Private data in a public-scope note | leak risk | gate private (private TOML, bypass IPs); security class; review before public; one visibility function; purge |
| Restore brings back a stale halt or sentinel | rounds resume wrongly | coordination keys are never restored; empty start; sentinel procedure with the Prometheus halt check |
| Restore pod deletes backups | lost backups | read-only S3 identity, `--no-lock` |
| Corrupt dump or truncated AOF | restore fails | the other path (AOF drilled in S5, RDB monthly in S6); `aof-load-truncated`; 7 daily snapshots; the next push fills memories again |
| Valkey rollback below 9.0 | store does not start | version guard, CLUSTER.md statement, restore pods on the production digest |
| Restore test not run | durability not proven | the mode-on pull request needs its evidence; BackupRestoreTestStale |
| Same note name on two machines | collisions | the identifier holds the client and the harness; review pairs |
| Echo of a digest fact into a note | duplicate entries | the digest leaves out the entries of the same harness; the adapter skips notes that cite an entry id; `echo_candidate` flag to the review |
| Wrong local note keeps steering sessions | stale guidance | the stale state survives pushes (known rev); the header lists the note with "fix or delete" |
| Lost push state | mass tombstones | push is stateless; tombstones over 10 % are refused |
| Newer client, older server | broken calls | contract and schema negotiation |
| Schema change | old entries unreadable | additive fields only; readers ignore and writers keep unknown fields; a breaking change needs a new key version and a record that supersedes ADR 0047 |
| Plan mode hides inactivity | false `ok` | plan records `planned` with counts; mode gauge |
| Review queue fills with due entries | no slots for pairs | fixed slots; confirm moves `review_by` |
| Batch gauges vanish between runs | alerts never fire | `max_over_time` forms; continuous gauges from the server |
| Node loss | store pod restarts | Longhorn attaches the volume again (about 2 min in the Open WebUI trial); Recreate strategy |
| Job proposal not sent | lesson lost | counted as `unsent`; recurring lessons come back |

### 14. Migration, deletions and schema rules

Order (by `depends_on`): S1 first. Then S29, S26 and S4. The change of #9153 is archived (`openspec/changes/archive/2026-12-13-9153-give-5-product-metrics-a-series`). Then the core slices S8, S9 and S10 (#9640) in this order: S9 depends on S8, and #9640 depends on S9. A builder may close them in one pull request with one `Closes` line each (ADR 0058, AGENTS.md rule 1), and nothing requires one pull request. Then the other slices. No slice gets a claim at filing (decision 19).

Delete:

- **S8:**
  - `_ensure_tracker_issue`, the `tracker_comment_insights` input, and the `BRAIN_UNDURABLE_ENTRIES` gauge with its alert and panel;
  - `CONST_ROADMAP_BRAIN_TRACKER_MARKER` (`src/devops_cli/config/constants.py:3062`) and its readers (`src/devops_cli/roadmap/stores/store.py:1553`, `src/devops_cli/roadmap/project_review/publish.py:283`);
  - the dead tracker-comment path of `src/devops_cli/roadmap/project_review/publish.py`: `_find_tracker_issue` (`:281`) and `_upsert_tracker_comment` (`:310`), with their tests in `tests/roadmap/project_review/test_review_publish.py`, the requirement "Link the published review on the GitHub tracker issue" (`openspec/specs/roadmap-project-review-page/spec.md:171`) and their docs. No open epic carries the marker today (0 of 3 open `type/epic` issues), so publish posts no comment;
  - `_correct_stale_blocks`, the signals stub (`src/devops_cli/roadmap/brain_upkeep.py:763-767`) and `_merge_tools_by_canonical_id`;
  - `DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_CAP_USD` and `DEFAULT_ROADMAP_BRAIN_EVALUATE_CAP_USD`;
  - the 4 `brain-events` XADD sites (`brain_audit.py:183,230`, `brain_index.py:445`, `brain_proposals.py:344`) and `CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES`;
  - the decision points `brain.merge_same_need` and `brain.entry_quality` (`brain_merge.py`, `brain_quality.py`, their imports and rows in `decision_registry.py:15-16` and `:27-28`, `brain_merge_same_need_cuts.json`, `brain_entry_quality_cuts.json`, and their catalogue entries).
- **S9:**
  - the 45-day EXPIRE on accepted entries; `brain-insight` keys become fields of `brain-entries`;
  - the `created_at` term of `_proposal_id` (`src/devops_cli/roadmap/brain_proposals.py:179-185`) and `getpass.getuser()` as the author;
  - `_delete_stale_keys` and `_merge_insights_by_jaccard`, rewritten on the validity fields.
- **S10:** `ok` in plan becomes `planned`.
- **S13:** nothing. It adds the Deployment `brain-mcp` and deletes nothing of `mcp-server`: its job roles, ClusterRole, tokens, Secrets, `envFrom` and NetworkPolicies stay for the planning-role connection of Open WebUI (decision 6).
- **S15:** the "workstation has the local tier only" docstring (`brain_service.py:15-19`) and the `brain_index_for → None` path for a workstation.

Keep: `brain_entries`, `brain_index` (S with TTL), `brain_sync`, `brain_digest`, `brain_audit` (without XADD), `consolidate*.py`, `stores/brain_issues.py` (class C), the local tier as the outage fallback, and `brain.reference_relevance`.

Schema rules (the durable-entries spec; ADR 0047 rule 7 as written):

1. Durable entries keep the key version v1. A record changes only by added optional fields, and the `schema` integer counts those additions.
2. Readers ignore unknown fields. The writer function keeps unknown fields when it rewrites a record, so an older release does not drop them.
3. A release at least 1 day and one homelab tag older reads each field that a new release writes (the stage deadline is 3 h), so a rollback to that release is safe. Release notes name the floor.
4. A change that is not additive needs a new key version, a migration through the writer function, and a record that supersedes ADR 0047 (`docs/adr/README.md:76`).
5. No step deletes an entry because of its schema.
6. The MCP contract has its own integer (decision 6).

Data: no durable data exists today. Old proposals and `brain-events` keys expire on their TTL.

### 15. Record changes

Two records supersede ADR 0023. The precedent is change 5245: ADR 0047, 0048 and 0049 each set `supersedes: ["0021"]`. The record files hold the text. On 2026-12-13, this change measured the record files with the project code (`adr_of`, `_body_words`, `count_tokens`, `rejects`). A later edit of a record changes its measure, so the pull request measures again and writes the result in its body (task 5.1).

- **ADR 0071 (new), no kind.** `docs/adr/0071-the-check-reads-a-brain-digest-through-two-cache-tiers.md`, title "The check reads a brain digest through two cache tiers" (10 words, slug of 54 characters). Front matter: `status: proposed`, `date: 2026-12-13`, `decision-makers: [owner]`, `issue: 9643`, `tracker: 4624`, `supersedes: ["0023"]`. It restates the kept rules of ADR 0023 sections 1, 2, 5, 6, 7 and 8 and the 7 kept rejected options. Its bounds name their settings or specs, with no number that a setting holds (ADR 0048). Item 7 keeps only `brain.reference_relevance`. Item 8 restates the `valkey-devops` rule in force: the user `default` is off, and private data goes there only under a role user that allows it. Measure: 976 body words and 254 entry tokens; `rejects()` gives hishel only.
- **ADR 0072 (new), `kind: tool`.** `docs/adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md`, title "Agents keep a hosted shared project brain in valkey-roadmap" (9 words, slug of 59 characters). Front matter: the same keys, plus `amends: ["0025"]`. Measure: 1,000 body words and 330 entry tokens. The record is at the 1,000-word limit, so a later fix must first remove words. `rejects()` gives only the 12 memory and eval tools. No option that is not chosen has a tool in use as its head noun, so `rejects()` gives False for each such tool, and the test of task 1.4 holds this. Its Confirmation names the tests that hold today (`tests/roadmap/test_brain_proposals.py`, `tests/valkey/test_roadmap_state_acl_contract.py`) and the issues of S9, S12 and S13.
- Options use the template form `**Subject**: reason`. `adr.py:511-540` cuts the subject at a colon at the top level. `rejects()` reads the head noun of each subject that is not chosen as a refused tool, after it drops a prepositional tail (`_PREP_TAIL`, `adr.py:79-83` and `:593`).
- **Status of the new records.** Both records say `status: proposed` until the last commit. The last commit of the pull request archives change 9643 and sets both records to `status: accepted` with the `body-hash` that `tests/invariants/test_adr_records.py` prints. In that commit, the status change, the constant comment and `uv run devops docs generate` come first, because the Status column of the ADR index shows the status (`src/devops_cli/docs/adr_records.py:135-140`). `uv run devops openspec archive 9643-hosted-shared-project-brain` runs last, because it refuses while a task is unticked (`src/devops_cli/openspec/archive.py:93-126`). Each record has the `Status History` line `2026-12-13: Supersedes ADR 0023 (#9643).`
- **ADR 0023:** `status: superseded`, `superseded-by: ["0071", "0072"]`, and the lines `2026-12-13: Superseded by ADR 0071.` and `2026-12-13: Superseded by ADR 0072.` The body does not change.
- **ADR 0025:** `amended-by` adds `0072`, and the line `2026-12-13: Amended by ADR 0072, section 2.` ADR 0072 changes section 2 so: archived OpenSpec Decisions and Rejected alternatives join the docs tier as doc class `decision` (`docs/agent/archive` stays out); "one fact has one source" holds for facts from git and GitHub; an agent entry cites its provenance. This is its third amendment (ADR 0048 and the owner amendment of #5163 came first), so its next change supersedes it. Its fact lines concern counts and paths, not rules, so `docs/adr/README.md:76` does not apply.
- **ADR 0047: no change.** Durable entries are the brain insights of its section Derived insights. Each key has one owner (rule 5). Records change only by optional fields that readers ignore and writers keep, so no code reads two versions (rule 7). A breaking change needs a new key version and a record that supersedes ADR 0047. S10 adds no fact line to ADR 0047, because the run time is not in its body.
- **The next change of ADR 0047 must supersede it.** Its body contradicts the code: its `Status History` line of 2026-12-08 records that "no brain task is due by `due_jobs`". `docs/adr/README.md:76` says: "When the body of a record contradicts the code, the next change supersedes the record." So no change amends ADR 0047 again, and no change adds a fact line to it.
- **`docs/adr/README.md:106`:** correct the sentence. An option that says `deferred` does not refuse its tool (`rejects()`, `src/devops_cli/roadmap/adr.py:599-609`, #8529).
- **Budget.** Before the change: 44 records in force and 10,777 tokens, ADR 0069 newest at 143 tokens (`_in_force_repo_adrs()` on HEAD `4d3500cd9`). While the new records are proposed, 43 records are in force (ADR 0023 is superseded), with 10,474 tokens and ADR 0069 newest at 143 tokens. When both are accepted, the records give 45 records and 11,058 tokens of the 12,200 cap, a margin of 1,142 tokens, with ADR 0072 newest at 330 tokens. After the rebase on change 9355, the pull request measures the newest entry and the total again and writes both in its body. The comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (`src/devops_cli/config/constants.py:4023`) takes the form that `_parse_adr_cap_comment` of `tests/roadmap/test_roadmap_adr.py` parses, for example `# The 45 ADRs in force keep newest ADR 0072 at 330 tokens of options and 11,058 tokens in total; the cap keeps at least a 1000-token margin.` Task 1.5 sets it to 43 records. Task 5.1 sets accepted and then the count, the newest record, its tokens and the total that the test measures after a rebase on `origin/main` (change 9355 may add ADR 0070 first).
- **No change:** ADR 0022, 0029, 0033, 0038, 0042, 0044, 0047, 0048, 0049, 0052, 0061, 0063, 0064 and 0066. These records constrain the design:
  - the new keys fit section 5 of ADR 0022;
  - the router API stays read-only (0029);
  - the token stays on push-secrets and the keyring (0033);
  - two brain decision points leave the catalogue, and `brain.reference_relevance` follows 0044;
  - no stream is a trigger queue (0049);
  - schedules are CronWorkflows (0052);
  - the agent container gets no credential (0061);
  - the restore pod lives in homelab (0063);
  - no Tier B route (0064);
  - the brain server holds a scoped Qdrant JWT (0066).

**Map of ADR 0023 sections:**

| ADR 0023 | New place |
| --- | --- |
| section 1 (project context of one check, code rules, empty digest, area check) | ADR 0071 items 1-2 |
| section 2 (tiers, read order, listing snapshot, write order, size limit, breaker, timeouts, gidgethub, `run_gh`) | ADR 0071 items 3-5; the workstation tier: ADR 0072 item 4 |
| section 3 (classes, durable copies, intake, keys, one repository) | ADR 0072 items 1-3 and 5; the tracker issue, the run comments and the undurable gauge are dropped, as ADR 0047 dropped hidden blocks |
| section 4 (runs, engine parts, bounds, audit, safe stop) | ADR 0072 item 6; due marks and the workstation-only GitHub writes are dropped |
| sections 5 and 6 (row `brain`, canonical tool id) | ADR 0071 item 6 |
| section 7 (decision points, rule of three, private repository) | ADR 0071 item 7 (only `brain.reference_relevance` stays) |
| section 8 (shared caches) | ADR 0071 item 8, restated as the rule in force |
| Considered Options (7 rejected options) | ADR 0071 Considered Options |

**In the same pull request (S1):**

- Move the citations of ADR 0023: 60 in 36 files by the helpers of `tests/invariants/test_adr_superseded_citations.py`, and the 5 living specs. The verification of the citations group is the citation test.
- Run `uv run devops docs generate` once for the index (a later agent of this pull request runs it).
- Add a test: for each tool in use that a new record names, `rejects()` on that record is False. The tools are those that a chosen option names, and those that the reason of a rejected option names (`MCP server`, Open WebUI, Argo CD and Grafana in ADR 0072).
- Title the pull request `refactor(roadmap): ...`. The change edits ADR 0023 citations in comments of Python files under `src/` (`src/devops_cli/github/release_title.py:58-78`).
- Change 9643 sets `skip_specs: true`. The index truth fix moves to S9.

### 16. Documents to change

- **S1 (true at merge):**
  - the ADR 0023 citations, moved by the map of decision 15;
  - `docs/SERVICE_PATTERNS.md` ST1 (Valkey holds durable brain insights; never the only copy of a person decision), ST2 (brain insights beside coordination and cache keys, as ADR 0047 Derived insights says), ST3 (durable writes return an error) and ST5 (cite ADR 0072);
  - `ARCHITECTURE.md:231`; `CONTEXT.md:178` (the term "Project brain" only);
  - `.agents/skills/project-brain/SKILL.md:29` and `:50` (`brain_add` is in no network role today);
  - `docs/ROADMAP_WORKFLOW.md:68-69`: brain-weekly is planned, not built; the setting column of the brain-daily row is `roadmap.brain.mode`;
  - an environment note at `k8s/README.md:27` and `docs/CLUSTER.md:359` (homelab patches Longhorn and k8up);
  - `docs/adr/README.md:106` (deferred options);
  - the constant comment and the ADR index.
- **Core slices (S8, S9 and S10):** S8 changes `docs/roadmap/decision-points.md` (two points removed) and the docs of the tracker-comment path of `project_review/publish.py`. S9 changes `docs/CLUSTER.md` (ACL users) and the `CONTEXT.md` term "durable entry". S10 changes SECURITY.md rule 13 (brain entries to model groups), rules 14 and 17 (brain entries, the review, the curator) and the Agent Steps rows for accept and review, and `docs/ROADMAP_WORKFLOW.md` (brain-daily time).
- **With each other slice:** SECURITY.md (a `brain-mcp` part of the MCP section, the rows of `roadmap.brain.token` and Secret `devops/brain-mcp`, and leak containment in S13; purge retention in S11); `docs/CLUSTER.md` (RDB snapshot and downgrade note in S4; restore runbook in S11; a `brain-mcp` section beside the MCP server section in S13); `k8s/README.md` (the Cluster Secrets row of `devops/brain-mcp` in S13); `docs/CONFIGURATION.md` (`roadmap.brain.*`) in S26, S9, S12, S15, S16 and S29; `docs/ROUTINE_TASKS.md` (the S7 routine) in S7; `CONTEXT.md` term "brain endpoint" in S13; README rows, `k8s/README.md` and the project-brain skill as each behavior lands.

### 17. Open tools and build cost

AGENTS.md rule 3: each part names its tool, and each built part names its cost (estimates).

- **FastMCP 4.2.5:** server, `TokenVerifier`, `Client`. Built on it: the brain role table, the option `--role` and a `client_id` argument of `BearerTokenVerifier`, about 0.4 M tokens. **Kubernetes manifests** in the pattern of `k8s/devops/mcp-server/`: the `brain-mcp` Deployment, Service, ServiceAccount, NetworkPolicies, the Secret row of `cluster_secrets.py`, the `/brain/mcp` check, alerts and the Sloth spec, about 0.4 M tokens and 0.5 agent-day. Both are part of the S13 estimate.
- **Valkey 9.2:** hashes, hash field expiry, `MEMORY USAGE`, ACL, RDB snapshots. **`limits[valkey]` 5.8.0** for rate caps. **`ai/lexical.py`** BM25. **`EmbeddingsEngine`** and numpy for consolidate. Built: the entry store and tier, about 1.5 M tokens.
- **k8up and restic, a Kubernetes CronJob:** the metric and alert of homelab#1029. Built: the restore component and the check script, about 0.4 M tokens.
- **Privacy:** the sanitizer, `scan_injection_text`, gitleaks 8.30.1 and its TOML rules. Built: the gate with the exact-value and entropy rules, about 0.7 M tokens. The design considered detect-secrets (Apache-2.0) for the entropy rule. Its maintenance is not verified, and the rule needs about 40 lines.
- **Review:** the `refine.judge` pattern. **Grades:** `job_result.py`, `devops roadmap eval grades`, the grade report. Built: the rubrics, the slots and the outcome join, about 1 M tokens.
- **Evals:** pytrec_eval (#5496). **Hooks:** native harness hooks and the Kilo `instructions` list.
- **Memory adapters:** no open tool exports Claude Code or Kilo memory to a shared store. OMP is pre-1.0 with no reference implementation. Built: 2 adapters and the stateless push, about 1.8 M tokens and 1.5 agent-days.
- **ACE** is a method, not a library. #4693 builds it at the cost of its plan.
- **Total of the new slices** (an estimate, not verified): about 24-29 M tokens and 20-26 agent-days over the slices of decision 18. The largest are S10 (about 2.3 M tokens), S13 (about 2.2 M), S9 and S12 (about 2 M each), S16 and S17 (about 1.8 M each) and S19 (as planned in #4693).

### 18. Slices and order

Each requirement of the core slices has one owner folder, so no two active changes MODIFY one requirement (`openspec/config.yaml:28`). A placeholder in double braces is an issue that the GitHub steps of decision 19 file before the merge.

| Slice | Issue | Main files | Order edges | Planned delta |
| --- | --- | --- | --- | --- |
| S1 | #9643 | `docs/adr/*`, 36 citation files, SERVICE_PATTERNS.md, ARCHITECTURE.md, CONTEXT.md, SKILL.md, ROADMAP_WORKFLOW.md, k8s/README.md, CLUSTER.md, constants.py comment, change 9643 | first | none (`skip_specs: true`) |
| S2 | #9636 | as filed: RAG scope by repository, server-side doc_class filter | none | as filed |
| S3a | #5496 | the eval set: about 25 queries on ADR rules and docs | none | ai-retrieval-gold-set ADDED |
| S29 | #9684 | config/settings.py (override load), tests, CONFIGURATION.md | after S1; before S26 | the capability that holds the RowMode requirements, ADDED |
| S26 | #9687 | roadmap/brain_gate.py (new), commands/brain.py, settings.py, defaults.py, pyproject package data, CONFIGURATION.md | after S29; before S7 and S9 | project-brain/gate (new, 11 requirements) |
| S4 | #9685 | k8s/devops/valkey-roadmap/valkey.conf, CLUSTER.md | after S1; before S8 | roadmap-state/store MODIFIED |
| S7 | #9688 | docs/ROUTINE_TASKS.md; agent step and weekly routine, no product code | after S1 and S26 | none |
| S8 | #9689 | brain_upkeep.py, brain_merge.py and brain_quality.py (deleted), decision_registry.py, project_review/publish.py, instruments.py, the 4 `brain-events` XADD sites (decision 14), alert and panel, decision-points.md | after S1, S4 and #9153 (its change is archived); a core slice | project-brain/upkeep REMOVED ("Selections skip the tracker issue") and MODIFIED ("Transactions, audit trail, and instruments"); project-brain/index MODIFIED ("One transaction for each item", because S8 deletes the XADD at `brain_index.py:445`); roadmap-project-review-page REMOVED; metric-instruments REMOVED |
| S9 | #9691 | brain_proposals.py, brain_store.py (new), cluster_secrets.py, settings.py, defaults.py, CLUSTER.md, CONTEXT.md | after S8 and S26; a core slice | project-brain/durable-entries (new, 14); project-brain/proposals MODIFIED and ADDED; project-brain/index MODIFIED and RENAMED; roadmap-state/store MODIFIED |
| S10 | #9640 | brain_upkeep.py, commands/roadmap_brain.py, job_result.py, CronWorkflow and WorkflowTemplate manifests, prometheus-rules-values.yaml, alert fixtures, SECURITY.md, ROADMAP_WORKFLOW.md | after S9; a core slice | project-brain/upkeep MODIFIED and ADDED; project-brain/index REMOVED (no requirement that S8 or S9 changes); product-monitoring-content; metric-instruments; roadmap-job-grades if it lists job names |
| S11 | #9701 | brain_upkeep.py, commands/roadmap_brain.py, WorkflowTemplate (purge), CLUSTER.md, SECURITY.md | after S10; before S19 | project-brain/upkeep ADDED |
| S12 | #9692 | brain_service.py, settings.py | after S2, S10 and #9678 | project-brain/service MODIFIED and ADDED |
| S13 | #9693 | k8s/devops/brain-mcp/* (new: Deployment, Service, ServiceAccount, NetworkPolicies), k8s/devops/kustomization.yaml, commands/mcp.py (`--role`), ai/mcp/remote.py (`client_id`), ai/mcp/roles.py (the role `brain`), k8s/cluster_secrets.py (new row `devops/brain-mcp`), config/settings.py (`roadmap.brain.token`), k8s/mcp_server_check.py (the `/brain/mcp` check), prometheus-rules-values.yaml (alerts), the Sloth spec `k8s/devops/monitoring/slos/brain-mcp.yaml`, SECURITY.md, CLUSTER.md, CONTEXT.md, k8s/README.md; no file of `k8s/devops/mcp-server/` | after S12 and #9210; before S19 | project-brain/endpoint (new, 14); mcp-role-server MODIFIED (the role `brain` and `--role`); product-monitoring-content MODIFIED |
| S15 | #9694 | settings.py, defaults.py, CONFIGURATION.md, commands/brain.py, ai/mcp/server.py | after S13; before S16 | project-brain/service MODIFIED and ADDED |
| S16 | #9695 | stage and runner wrappers, prepare and publish, job prompts, settings.py | after S10 and S15; before S20 | project-brain/digest ADDED |
| S17 | #9696 | commands/brain_memory.py (new), adapters | after S15 | project-brain/memory (new) |
| S18 | #9697 | claude_settings.json.j2, `.agents/hooks.json` generator, commands/brain.py (hooks install) | after S17 | project-brain/memory ADDED; devcontainer-agent-config MODIFIED |
| S19 | #4693 | brain_upkeep.py, weekly manifests, alerts | after S10, S11, S12 and S13 | project-brain/upkeep ADDED; product-monitoring-content MODIFIED |
| S20 | #9698 | rag-ingest, brain_service.py, settings.py | after S2, S3a, S12 and S16 | project-brain/citation and rag-ingest ADDED |
| S22 | #6599 | as filed; reads the one entry store, public entries only, no body | after #4586, #4597 and S19 | as filed |
| S23 | #7389 | as filed; reads the ring store of S19 | after S19 | as filed |
| S25 | #9686 | docs reference check code, ROADMAP_WORKFLOW.md | after S1 | docs-reference-checks ADDED |
| S28 | #9700 | cluster_secrets.py, CLUSTER.md | after S13 and S16 | roadmap-state/store MODIFIED (3 requirements) |
| S3b | no issue yet; a conditional item of tracker #4624 | the eval set: about 25 queries on entries and archived decisions | after S3a, S20 and S24 | ai-retrieval-gold-set ADDED |
| S24 | no issue yet; a conditional item of tracker #4624 (daily row, then weekly row) | k8s/devops/configmap.yaml (mode on of a row) | after S10, S29 and dan-petty/homelab#1401 | none |
| LT | #9702, a child of tracker #4679 | src/devops_cli/roadmap/project_review/catalog.yaml, src/devops_cli/github/metrics.py (`get_item_age_metrics`, `ItemPhaseMetric`, `_emit_item_phases`), src/devops_cli/roadmap/stores/store.py (`Item`, `item_of`), tests/roadmap/project_review/test_review_catalog.py, tests/github/test_github_metrics.py | none | roadmap-project-review ADDED; roadmap-phases ADDED |
| S5 | dan-petty/homelab#1400 | homelab paths: AOF drill record, catalog `owned`, README K8up check | after #9643 | homelab |
| S6 | dan-petty/homelab#1401 | homelab paths: restore pod component, monthly CronJob | after S5 and homelab#1029; Dependencies name dan-petty/devops-cli#9685; release premise check on #9685 | homelab |
| S6b | dan-petty/homelab#1402 | homelab paths: suspended restore-entries CronJob | after S6; Dependencies name dan-petty/devops-cli#9701; release premise check on #9701 | homelab |
| S14 | dan-petty/homelab#1403 | homelab paths: Ingress `brain` to Service `brain-mcp`, middlewares, a NetworkPolicy from kube-system Traefik to the `brain-mcp` pods, ConfigMap values, private gitleaks TOML, catalog service `brain-mcp`, Sloth overrides | Dependencies name dan-petty/devops-cli#9693; release premise check on #9693 | homelab |

**Release premise checks (S6, S6b and S14).** Each of these homelab items names its devops-cli blocker in its `### Dependencies` section (S6: dan-petty/devops-cli#9685; S6b: dan-petty/devops-cli#9701; S14: dan-petty/devops-cli#9693), so the blocker rule holds it until that blocker closes. Its Proposed Solution starts with a premise check: read `targetRevision` in homelab `k8s/argocd/apps/devops.yaml`, and confirm that the release that it names holds the merge commit of the blocker (`git tag --contains <sha>` in a devops-cli clone). If not, the agent returns the item with the evidence and stops (AGENTS.md rule 2). No claim and no follow-up item gates the release.

The order of the requirement owners of the alert group is S10, then S13, then S19. S8 REMOVES the metric-instruments requirement "Brain undurable entries starts at zero" (`openspec/specs/metric-instruments/spec.md:363`). Its change of #9153 is archived. The counts stay far under 80 requirements a capability: gate 11, durable-entries 14, endpoint 14, memory 21, and upkeep about 35 after the change.

**LT (lead time, under #4679).** Two listing facts in `src/devops_cli/roadmap/project_review/catalog.yaml`, in the pattern of `listing.lead_time_median` (lines 56-110): `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85`. They read the issues closed as completed in the window, from `created_at` to `closed_at`, with the nearest-rank method, and give n. The definition says lead time from creation, not Kanban cycle time. The review compares the open item ages of `src/devops_cli/github/metrics.py:739-827` with p85. The count of aging items for each phase is a signals input of #4693. No Monte Carlo forecast: the repository has 0 open milestones (`devops gh api repos/dan-petty/devops-cli/milestones?state=open` on 2026-12-13), and ADR 0042 defers the GitHub issue fields that would hold dates (`docs/adr/0042-...md:28`). LT makes 0 new requests. Its first step is a failing case in `tests/roadmap/project_review/test_review_catalog.py`.

### 19. GitHub steps

`SECURITY.md:73` allows at most 20 item changes in one run. A second agent posts one coverage comment on #9643 after each run (SECURITY.md, section Agent Steps). Each new item body holds a `### Dependencies` section with the issue numbers of its blockers, because `body_dependencies` reads a blocker only under that heading (`src/devops_cli/roadmap/refine/refine.py:1640-1666`). A homelab item names a devops-cli blocker as `dan-petty/devops-cli#<n>`, and a devops-cli item names a homelab blocker as `dan-petty/homelab#<n>` (`src/devops_cli/roadmap/dependencies.py`, #6519).

**No follow-up issue and no claim at filing.** The `recover` row releases an `owner/agent` claim after `CONST_ROADMAP_INBOX_CLAIM_DAYS` days with no pull request, Job or branch commit (`docs/ROADMAP_WORKFLOW.md:115`), so a claim cannot hold an item for weeks. Stage leaves out a tracker (`src/devops_cli/roadmap/stage/stage_left_out.py`, kind `tracker`), and tracker #4624 already has a section "Conditional items (not filed)". So:

- The `### Dependencies` section holds each slice while it waits.
- Each step that waits for evidence after the merge is a `Pending an agent:` bullet of tasks.md or a conditional item of tracker #4624. The weekly routine of S7 reads the conditional items (below, Which holder lasts).
- A body states when a workstation agent must do a step: S7 reads the local memory folder; S9, S13 and S28 push a Secret from the keyring before their merge, as a `Pending an agent:` step of their own change; S5 needs the homelab kubeconfig. A workstation agent claims such an item when its blockers have closed, with `devops repos worktrees add`.
- The core slices S8, S9 and #9640 are sequential items: S9 depends on S8, and #9640 depends on S9. A builder may close them in one pull request with one `Closes` line each (ADR 0058, AGENTS.md rule 1). Nothing requires one pull request.
- S6, S6b and S14 wait for a devops-cli release through their Dependencies section and their release premise check (decision 18).

**Before the merge of S1** (group 4 of tasks.md; the agent of #9643 does each step):

1. **Run 1 (16 item changes).** File the 16 devops-cli slices with `devops roadmap intake --source` the URL of #4624, in this order: S29, S4, S25, S26, S7, S8, S9, S12, S13, S15, S16, S17, S18, S20, S28 and S11. Each body names #9643 and its blockers from decision 18 by number. In this order, each blocker exists before the item that names it.
2. **Run 2 (at most 20 item changes: 5 new items, 4 items with a Dependencies edit and a scope comment, and #4624).**
   - File LT with `--source` the URL of #4679, then the homelab slices S5, S6, S6b and S14 with `-R dan-petty/homelab` and `--source` the URL of #4624.
   - In one body edit of each item, add `- #9643` under the `### Dependencies` heading of #9640, #4693, #6599 and #7389. Also add `- #9691` under that heading of #9640, and `- #9640`, `- #9701`, `- #9692` and `- #9693` under that heading of #4693, because S19 comes after S10, S11, S12 and S13 (decision 18). Run 1 files S11, S12 and S13 first. Post one scope comment on each, with its new scope in this design: #9640 is S10, #4693 is S19, #6599 is S22 and #7389 is S23.
   - Set `type/epic` on #4624. Add the section `### Hosted shared brain (#9643)` to its body after its section "Ordered child list", with the ordered list of the filed slices and the blockers of each. Add S24 (the daily row, then the weekly row) and S3b to its section "Conditional items (not filed)", each with its conditions (below).
3. **Run 3 (at most 20 item changes).** A body that names a slice filed after it holds the text `slice <id> of #9643` at filing, because that slice has no number yet. Replace each such text with the issue number in the filed body. The same run adds `- #9678` under the `### Dependencies` heading of #9692, because #9678 changes the read scope of `brain_service.py` first.
4. **Coverage.** After each run, a second agent posts one coverage comment on #9643. The comment of run 2 also records the rescope of goal 4 of #9643: LT is a child of #4679, S5, S6, S6b and S14 are in dan-petty/homelab, and S24 and S3b are conditional items of #4624. Goal 3 (no spec delta) holds as written.
5. **Placeholders.** Replace each placeholder in double braces in every file of the pull request with its issue number: this change folder, ADR 0072, `ARCHITECTURE.md`, `CONTEXT.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/decision-points.md`, `src/devops_cli/roadmap/brain_proposals.py`, and the project-brain skill with its two copies. `! git grep --untracked -nE '\{\{(S[0-9]+b?|LT)\}\}' -- .` then finds no line.

On 2026-12-13, `devops gh issue view 9643` gave the label `type/refactor` and a `refactor(roadmap)` title, so no step changes them.

**After the merge** (`Pending an agent:` bullets of tasks.md):

- Post a scope comment on #9636 (S2: RAG scope by repository and the server-side doc_class filter that the brain docs tier reads), on #5496 (S3a: a brain-search arm of about 25 queries on ADR rules and docs, pytrec_eval nDCG@10 and recall@20 on the served path, a paired bootstrap) and on #4972. The brain-search arm of #5496 gates #4972, so the same step adds `- #5496` under the `### Dependencies` heading of #4972.
- Return #4693 with `devops roadmap return`. Its ready plan keeps the tracker body view and the key `roadmap:v1:brain-insights:<owner>/<name>`, which S8 and S9 replace. Refine then plans its S19 scope from this design, and its Dependencies hold it until S10, S11, S12 and S13 close.
- Post a scope comment on #4679. S8 removes the brain tracker issue, so decision 7 of #4679 (the weekly review comment on the brain tracker issue) has no target after S8. The release link line stays. S8 also deletes the dead tracker-comment path of `project_review/publish.py`. LT is a new child of #4679. Nobody closes #4679: it is the open tracker of the project review, with ordered children (AGENTS.md rule 2).
- File S24 for the daily row when the weekly counts of `brain_daily` plan runs on #4624 sum to 30 or more and a restore test has passed (`kube_cronjob_status_last_successful_time` of the restore test of S6 younger than 35 days). The weekly routine of S7 posts each count from `devops roadmap eval grades --window 7d` in one comment on #4624. One read cannot show 30 runs: the widest window of the command is 7 days (`docs/commands/roadmap.md:616`), and brain-daily runs once a day. Its blockers: #9640, #9684 and dan-petty/homelab#1401. Later, file S24 for the weekly row of #4693 when the weekly counts of `brain_weekly` plan runs sum to 30 or more.
- File S3b when the daily row is `on`, a scope holds 50 approved entries and S20 is live. Its blockers: #5496, #9698 and the S24 item of the daily row.

Each filing uses `devops roadmap intake --source` the URL of #4624. The section "Workflow follow-up" of tasks.md names tracker #4624 (its conditional items) as the follow-up issue.

**Which holder lasts.** The inbox lists a `Pending an agent:` bullet of an archived plan for 30 days only (`CONST_ROADMAP_AGENT_RETENTION_DAYS`, `src/devops_cli/roadmap/inbox.py:605-606`). It hides each bullet of the plan after the first result comment on #9643 (`inbox.py:649-650`). So the agent that takes the first bullet does each bullet whose condition holds, and it posts one result comment for all of them. The conditions of S24 and S3b hold weeks later: the daily row goes on about 5 to 6 weeks after S10 merges. So their bullets are the first notice only. No code reads the section "Conditional items (not filed)" of #4624 (`git grep -n -i 'Conditional items' -- src docs` gives 0 lines). The weekly routine of S7 (decision 9) holds S24 and S3b: each week it reads that section, posts the counts on #4624 and files each item whose conditions hold.

### 20. Person steps

- Merge each devops-cli pull request, the SECURITY.md change of rules 13, 14 and 17 included.
- In each S7 docs pull request, confirm or remove each decision claim line.
- Run, once on each workstation, the `devops config set roadmap.brain.url ...` line that `devops brain status` prints.
- Rotate `roadmap.brain.token` after a suspected leak.
- Name the sentinel write in a total-loss restore (`docs/CLUSTER.md:370`).
- Merge the mode-on pull requests.

Agents do every other step, homelab merges and pushes from the platform keyring included.

## Risks / Trade-offs

- **Two records replace one.** A reader follows two links. The map of decision 15 names the new place of each section of ADR 0023.
- **One more Deployment.** `brain-mcp` adds 100m CPU and 256Mi of requests, and a second set of manifests, probes, alerts and a Sloth spec. In exchange, the pod that the brain Ingress reaches holds only brain credentials: no ServiceAccount token, no RBAC, no Argo CD or Grafana token and no App key (decision 6). A leak of `roadmap.brain.token` or a flaw in the brain server process reaches brain data only, and a leak of `mcp.token` reaches no brain data.
- **The hosted brain shares a 128 MB store with the coordination keys.** A full store could refuse a coordination write. The 16 MiB total at each write, the 70 % fill guard, ValkeyMemoryNearBound and the revisit trigger of a dedicated Valkey bound this risk.
- **Agent text could become a false rule.** Decision entries are claims, never rules. Only a GitHub record binds, and a person confirms each S7 claim line.
- **Stored prompt injection.** Job text passes the gate, needs 2 runs and a review, and never enters a workstation start digest. The review is not a security control (SECURITY.md rule 14). The deterministic gate is the control.
- **No copy off the site.** A site loss loses the entries. The owner accepts this risk until a cloud target exists (homelab#343).
- **RPO of about 25 h.** A store loss can lose one daily accept batch of job and curator entries. Workstation memories come back through push.
- **Slow start of value.** Durable entries reach jobs and other clients only after the daily row is `on`, about 5 to 6 weeks after S10 merges. Each client sees its own pending entries until then, and the S7 routine files curate plan items before that.
- **A transcript keeps purged text.** Harness transcripts are out of reach of a purge. A leaked secret needs a rotation by a person.
- **ADR 0025 and ADR 0047 are near their limits.** ADR 0025 gets its third amendment, so its next change supersedes it. The next change of ADR 0047 supersedes it (decision 15).
- **Build cost.** About 24-29 M tokens and 20-26 agent-days over the slices (an estimate). Each slice has its own change and its own gate.

## Open questions

These items are not verified. The slice that names each item checks it first.

- Hash field expiry (`HSETEX ... FNX`, `KEEPTTL`) on Valkey 9.2.2 and in the Python client. S9 tests it against the image, with `execute_command` as the fallback.
- Whether `HLEN` counts fields that expired but are not yet reclaimed. An overcount refuses early, never late.
- The ACL category of `MEMORY USAGE` (assumed `@read`). S9 pins it.
- The live `used_memory` of valkey-roadmap and the live count of `brain-insight` and `brain-proposal` keys. S9 counts them first.
- The peak memory of a snapshot fork in a 256Mi pod. S6 records it.
- Whether Kilo writes `.brain/proposals.jsonl` under `--auto --pure`. If not, Kilo runs propose nothing, and the A/B reports each engine apart.
- Kilo behavior with an empty `instructions` file, and support of an absolute path there. S18 tests both.
- The restic path of the valkey-roadmap claim in the devops repository. S6 reads it from `restic snapshots`.
- Whether the Argo semaphore wait counts in `activeDeadlineSeconds`. The schedule margin holds either way.
- Whether the App installation of the brain workflow covers each repository that an owner-scope entry cites. Repair counts and skips the others.
- The Codex `memories_v2` format. Antigravity `injectSteps` on SessionStart (its docs say yes).
- kube-router behavior for a port-forward (the break-glass path only).
- The Valkey version that runs in the cluster. `k8s/devops/valkey-roadmap/kustomization.yaml:22` names the infra base `v0.39.5` at `4d3500cd9` and `v0.39.6` on `origin/main` (read on 2026-12-13). Both tags pin `docker.io/valkey/valkey` `9.2.2-alpine` (`devops gh api repos/dan-petty/infra/contents/k8s/bases/valkey/kustomization.yaml?ref=<tag>`, line 16). S9 reads the version of the live pod.

## Rejected alternatives

- **Supersede ADR 0047 in a separate record now**: ADR 0047 already makes brain insights durable in valkey-roadmap (section Derived insights) and allows one owner (rule 5); additive records keep rule 7. A supersession restates about 1,000 words and moves 36 citations in 24 files (the scope of `tests/invariants/test_adr_superseded_citations.py` at `4d3500cd9`) for no rule change.
- **Amend ADR 0047 a third time**: `docs/adr/README.md:76`: when the body contradicts the code, the next change supersedes. The ADR 0047 `Status History` line of 2026-12-08 records that "A brain task is due by `due_jobs`" is out of date.
- **Sourced, linked and unsourced decision states with a quote verifier and `person_merged_repos`**: the list sat in an override that agents merge (`src/devops_cli/config/settings.py:3359`; `docs/SDLC.md:366`). Short or rejected-option quotes matched, and 1 of 40 owner quotes appears in the docs. The docs tier already returns each rule with a citation (`indexer.py:198,665,690-702`; #8888).
- **The brain role in the existing MCP server**: Open WebUI holds the token of that server, and its pod holds Argo CD and Grafana tokens and a ClusterRole. Homelab `k8s/llm/values-open-webui.yaml:94-117` sets `TOOL_SERVER_CONNECTIONS` to `/planning/mcp` of `mcp-server`, and homelab `k8s/llm/store.yaml:50-94` copies `DEVOPS_CLI_MCP_TOKEN` into namespace `llm`, so the one token of `mcp-server` is in two namespaces. `k8s/devops/mcp-server/deployment.yaml` mounts a ServiceAccount token (`:41`), loads all of Secret `devops-cli` with `envFrom` (`:73`) and the Argo CD and Grafana tokens (`:92-102`), and `k8s/devops/mcp-server/clusterrole.yaml` gives cluster read rights. A flaw in the server process on the brain path could reach those rights. A separate Deployment `brain-mcp` costs 100m CPU and 256Mi of requests (decision 12) and gives least privilege and its own blast radius.
- **Stop the job roles of `mcp-server` and remove the Open WebUI planning connection**: the connection is live. `docs/CLUSTER.md:347` names it as the client of the server, homelab `k8s/llm/values-open-webui.yaml:94-117` sets it, and homelab `openspec/specs/open-webui/spec.md` holds the requirement "Tool connection to the MCP server". No owner decision removes it. An earlier revision assumed no client from `SECURITY.md:66`, but that line covers only the roadmap clients.
- **Keep the decision points `brain.merge_same_need` and `brain.entry_quality`, or fit a rule resolver on review labels**: neither has a production caller (`git grep -nE 'merge_ask_fn=|quality_ask_fn=' -- src` gives 0 lines). The review already labels the pairs. A fit needs 10 cases of each label at 5 pairs a run (`src/devops_cli/config/constants.py:4630-4631`).
- **Mode settings for each task of the daily brain run**: `docs/adr/0048-...md:46` gives one mode for each row in `roadmap.<row>.mode`, and `RoadmapBrainConfig` has one mode. Accept is the one writer of durable entries, so its mode gates each effect. The other tasks log plans.
- **Repair gated by plan mode**: the restore test needs the canary, and jobs need job digests, before mode `on`. Repair writes only derived data, and ADR 0048 plan forbids GitHub writes only.
- **Alerts with `for:` clauses on gauges of a batch pod**: `docs/TELEMETRY.md:12-17`: a command flushes at exit and each 60 s while it runs, so the series exists about 5 minutes a day. BrainTaskLate (`prometheus-rules-values.yaml:1163-1166`) cannot fire today.
- **Traefik `allowEmptyServices` for the brain SLI**: it is an option of the one `kubernetesIngress` provider of the cluster (homelab `k8s/ingress/traefik-values.yaml:15-17`), so it changes every Ingress from 404 to 503 for an endpoint with one client. SLO 5 already accepts the gap with no endpoint, and BrainMcpDown covers it. MCP tool errors arrive as HTTP 200, so the server counter is the SLI source.
- **Page alerts on the brain SLO**: `docs/guidelines/sre.md:55`: fewer than 20 events in the long window gives "low sample" and no alert. One workstation client makes few reads an hour.
- **Byte caps for each scope with no enforced total**: the caps of revision 3 summed to about 56 MiB for 8 scopes, while the server cache, its limit and the alert assumed 16 MiB.
- **A local push state file with a daily `--all` resend**: known revs of stale or retired entries came back as new proposals each day, and a lost state file needed a special path. The backfill alone is about 269 notes (decision 7), so a daily resend sends about 269 records a day. `brain_list(client=self)` gives the same truth with no state.
- **Dedupe on pending and active only**: a resend of a stale or capacity-retired rev made a new proposal, and it undid wrong feedback and capacity retirement each day (third review). The stateless push of decision 7 sends each local note that the server does not know, and stale and retired entries are neither pending nor active (decision 9, Hygiene). Today a resend is always new: `_proposal_id` hashes `created_at` (`src/devops_cli/roadmap/brain_proposals.py:179-185`).
- **Support counted by topic key alone, or by a guessed Jaccard cut**: broad keys such as `path:<file>` cover unrelated lessons, so the first body wins and an injected body gets support. ADR 0044 rule 4: a guessed cut is used only in shadow.
- **Used ids taken from plan, patch or commit text**: stage patches hold the change folder only (`src/devops_cli/roadmap/stage/stage_job_phases.py:716-721`), so ids would stay in public OpenSpec text after a purge. The exposure from prepare is deterministic.
- **The brain-use hash with impressions and a useful rate**: no action used the rate, and digests read from a local file never reach the server: the Claude Code hook prints a cache file and makes no network call (decision 7, Pull). Due entries come from `review_by` and confirm ops.
- **A strict class order in the review queue**: due entries passed `review_by` within 60 to 90 days, and a confirm moved nothing, so pairs got no slot from about day 90.
- **Digest cache files under `.data/agent/brain` in the checkout**: `.gitignore:74` ignores `.data`, so worktree sessions had no cache (161 worktrees here), and the Antigravity server and the Claude hook used different folders.
- **A project `kilo.jsonc` `instructions` entry for the digest**: a stage Job runs Kilo in the clone, which holds the tracked `kilo.jsonc`, with the `KILO_CONFIG_CONTENT` of `stage_engine_kilo.py:56-89`, and the clone holds no cache file. Stage Kilo uses isolated XDG folders (`stage_engine_kilo.py:85-88`), so a user-level entry never reaches jobs.
- **Wide `brain-*` ACL patterns for `agent`, `router` and `sweep` until S28**: `src/devops_cli/k8s/cluster_secrets.py:94-107`: every job pod could read all private entries, and the router could write durable entries, through the whole rollout. Old code uses only old kinds, so explicit lists are safe in S9.
- **Private workstation entries in the job digest of a private repository**: they are not on GitHub, and rule 13 covers repository text, not workstation memories.
- **The global Qdrant read-only key in the brain server**: it also reads the Open WebUI collections (homelab `values-open-webui.yaml:28-37`), and the brain server is the first devops-cli process that a client outside the cluster reaches. ADR 0066 gives a scoped JWT pattern.
- **detect-secrets as a dependency for secrets with no prefix**: only its high-entropy plugin is needed, about 40 lines, and its maintenance state is not verified. The exact-value rule catches the platform values that the process holds.
- **A plain fenced block around entry bodies**: a body with a backtick or tilde fence closes the block and puts its text outside the data block. CommonMark 0.31.2, section 4.5 (Fenced code blocks): a line of at least as many backticks or tildes as the opening fence closes the block.
- **Agent rotation of the token after a suspected leak**: AGENTS.md: only a person rotates an exposed credential (SECURITY.md Agent Steps, Credential rotation).
- **A restore-entries task with restic in the product-base WorkflowTemplate**: it puts homelab Secret names, the restic image and the S3 endpoint in the product base (ADR 0063), and the k8up Secret has `s3:*` on `backups-devops` (homelab `k8s/object-store/writers.yaml:398-401`).
- **brain-daily at 01:30 UTC with an end-of-run snapshot**: the steward chain (resolve at 00:15 with a 3600 s deadline, split at 00:30) could push the end past the 03:00 copy. brain-weekly on Monday at 00:30 collided with split (`k8s/devops/cronworkflow-roadmap-split.yaml`: `30 */6 * * *`).
- **A full restore of the dataset, coordination keys included**: a dump can be about 25 h old and brings back a stale sentinel or halt (`docs/CLUSTER.md:370`; ADR 0047 rule 8).
- **A row mode set in the homelab override layer**: agents merge homelab pull requests (`docs/SDLC.md:366`), so "the merge of a person sets the mode" (`docs/adr/0048-...md:48`) would not hold.
- **S7 items with up to 10 decisions as plain docs text**: the only control is the person merge (SECURITY.md rule 14), and agents invent owner rules: 61 of 273 notes cite no source.
- **A follow-up issue that holds the steps after the merge and claims the slices at filing**: the `recover` row releases an `owner/agent` claim after `CONST_ROADMAP_INBOX_CLAIM_DAYS` days with no pull request, Job or branch commit (`docs/ROADMAP_WORKFLOW.md:115`), so a claim cannot hold an item for weeks, and such an issue would need a renewal of its claim in each run. Stage leaves out a tracker (`src/devops_cli/roadmap/stage/stage_left_out.py`, kind `tracker`), and tracker #4624 already has a section "Conditional items (not filed)". So the Dependencies sections, the release premise checks (decision 18), the `Pending an agent:` bullets of tasks.md and the conditional items of #4624 hold the steps (decision 19).
- **Workflow follow-up bullets with no owner for later waves**: `openspec/config.yaml:48` allows only bullets that name a follow-up issue or a pending check. So each bullet of tasks.md names tracker #4624 or starts with `Pending an agent:`.
- **A spec delta in the refactor change 9643**: `openspec/config.yaml:19`: a change with no behavior that a consumer observes sets `skip_specs: true`. S9 already modifies project-brain/index.
- **One record that supersedes ADR 0023**: the kept rules plus the new decision pass 1,000 words, and `docs/adr/README.md:73` asks to restate each kept rule. Precedent: change 5245.
- **Option form `**Subject:** reason`, or an option that is not chosen with a tool in use as its head noun**: `src/devops_cli/roadmap/adr.py:511-540` cuts the subject at a colon at the top level. `rejects()` reads the head noun of each subject that is not chosen as a refused tool, after `_option_names_tool` drops a prepositional tail (`_PREP_TAIL`, `adr.py:79-83` and `:593`). So "The brain role in the existing MCP server" refuses no tool. With `inside` in place of `in`, `rejects()` on ADR 0072 for `MCP server` gave True on 2026-12-13, because `_PREP_TAIL` does not hold `inside`.
- **Stored entry vectors or a Qdrant collection for entries**: the embedding caches key a vector on the model and the text (`src/devops_cli/ai/rag/embeddings.py:105-146`). Intake embeds at run time and keeps no vector, and BM25 answers first.
- **CloudNativePG `brain-db` as the system of record**: `docs/adr/0047-...md:19` records the owner choice of Valkey AOF, k8up and a tested restore. CNPG costs about 0.9 GiB of requests, a Postgres client and migrations for about 1 MB of data.
- **A memory layer: mem0, cognee, letta, Graphiti, LightRAG, Apache AGE or Hindsight**: each tool except Apache AGE keeps a store of its own and calls a model to extract the facts that it keeps, so no source rebuilds them. The alternatives checks of #4682 gave `none` for mem0 for this reason (`openspec/changes/archive/2026-11-28-4682-alternatives-check-reads-brain-digest/proposal.md:49`). The check of #8439 gave `none` for Graphiti, which indexes facts (`openspec/changes/archive/2026-12-06-8439-refine-dated-text-rule/proposal.md:23`). Apache AGE is a Postgres extension, so it needs a Postgres, with the cost of the CloudNativePG option above. The licence is not a reason: `devops gh api repos/<owner>/<name> --jq .license.spdx_id` on 2026-12-13 gave Apache-2.0 for mem0, cognee, letta, Graphiti and Apache AGE, and MIT for LightRAG and Hindsight.
- **An eval or catalog platform: Langfuse, Phoenix, MLflow, DevLake or Backstage**: prior research: each needs its own database and RAM. #5164 rejected Langfuse and Arize Phoenix: a second store, and Phoenix is ELv2 (`devops gh issue view 5164`). MLflow needs a tracking server (`openspec/changes/archive/2026-12-08-6397-jev-eval-score-in-grades/proposal.md:22`). DevLake cannot join `plan=` result lines to plan labels (`openspec/changes/archive/2026-11-29-5603-stage-plan-outcome/proposal.md:30`). Backstage cannot read `k8s/catalog.toml` or render the Argo CD Applications (`openspec/changes/archive/2026-11-25-5535-k8s-service-catalog/proposal.md:32`). pytrec_eval, Prometheus and Loki cover the need.
- **A dedicated `valkey-brain` instance now, `valkey-runs`, or the reports buckets**: about 1 MB of durable data against 128 MB. `valkey-runs` has no write since 2026-10-06 and no backup (#8999). The reports buckets allow an anonymous GET.
- **Expose valkey-roadmap, or router write routes**: no harness speaks RESP, and an ACL checks no content. ADR 0029 keeps the API read-only.
- **Memories as GitHub hidden blocks, files in git, or pulled into native memory folders**: ADR 0047 dropped hidden blocks, and devops-cli is public. Native writes loop, and MEMORY.md is at 158 of 200 lines.
- **A per-run token in the agent container now, OAuth 2.1, or a public Tier B route**: the token needs an amendment of ADR 0061 and has no measured gain. OAuth adds an IdP for one person. ADR 0064: no remote agent needs the brain.
- **One hit for each file inside #9636; full OMP adoption; GEPA now**: #9636 changes no ranking. OMP is pre-1.0 with no reference implementation. GEPA 0.1.4 needs Python below 3.15.
- **Close #4679 after the merge**: #4679 is the open tracker of the project review, with ordered children, and AGENTS.md rule 2 says "Never return a tracker". Only its decision 7 (the weekly review comment on the brain tracker issue) loses its target when S8 removes the tracker issue. Its release link line stays, and LT becomes one more of its children. The tracker-comment path of `project_review/publish.py:281-327` finds no target today: 0 of 3 open `type/epic` issues hold `<!-- devops-roadmap-brain-tracker -->`. So an agent posts a scope comment on #4679 after the merge (a `Pending an agent:` bullet of tasks.md).
