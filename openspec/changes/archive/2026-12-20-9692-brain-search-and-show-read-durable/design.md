# Design: Brain search and show read durable entries (#9692)

The design of #9643 (decisions 2, 3, 5, 6, 8 and 12, archived in `openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) and ADR 0072 govern. This file records only what this change decides on top of them.

## Decisions

### 1. Module layout

| Module | Holds | Callers |
| --- | --- | --- |
| `roadmap/brain_visibility.py` (new) | `Reader` (the caller of a read), `allowed_visibility`, the caller table | `brain_service.py`, `commands/brain.py`, later #9693 |
| `roadmap/brain_service.py` | `search_brain`, `read_brain_entry`, the entries tier, the parallel run, `list_entries`, `digest_for` | `commands/brain.py`, the MCP brain domain |
| `commands/brain.py` | `list` and `digest`, the new ids of `show` | the CLI and the MCP generator |

The entries tier (the cache, the filter, the rank and the hit form) is in a new module `roadmap/brain_durable.py`, because the name `brain_entries.py` is taken by the index entry type. The list and the digest go there too. The visibility function stays in its own module, because #9693 calls it from the server.

### 2. One visibility function

`allowed_visibility(reader, scope)` returns the set of `(scope, visibility)` pairs and the label rule for each. `Reader` holds the origin class, the client, the session repository and whether the session repository is public. The brain server sets the `Reader` from the token (#9693). A workstation call sets it from the settings. The rows follow the caller table of the issue, one test for each row (task 2.1). Repository visibility comes from the same source as the index read of #9678.

### 3. The entries tier

- A process cache holds the readable entries of each scope, text only, at most the 11 MiB entries budget of decision 12 of #9643.
- Each call reads `roadmap:v1:brain-rev` with one `HGETALL`. A scope reloads when its rev differs, at most once in 30 s for each scope. A change of `purged_at` reloads at once.
- The filter runs before the rank: `allowed_visibility`, `state` `active`, `review_state` not `rejected`.
- The rank is `bm25_scores`. The dense arm, the near-duplicate collapse and the grouping by file are three settings, each `false`. The eval arms of #5496 and S3b decide when each goes on.
- A pending proposal of the caller's own client appears marked `pending`. A pending proposal of another client never appears.
- An entry with an injection mark or an action-text mark stays out of each digest. It appears only in an explicit search, marked.

### 4. Hit form

Each hit has: `tier`, `entry:<id>`, `title`, `snippet`, `links`, `kind`, `decision` mark, `visibility`, validity, `state`, `review_state` and `origin_class`. A decision entry carries the text "claim, not a rule", its `recorded_in` path when one exists, or "possibly replaced". The body is a JSON string inside a fenced data block marked with its origin. JSON escaping gives a body no raw fence and no raw U+E0000 character, so no body can close the block.

### 5. Time limits

The tiers run in parallel under one deadline `server_budget_seconds`. Each tier limit is passed to its client, so the socket stops the call. An outer deadline cannot stop a worker thread. A tier that fails or times out is `unavailable`. The digest tier opens no socket, so it runs beside the other tiers and has no deadline: its first build of a commit took 10.7 s on this repository (measured 2026-12-20) and a cache holds the next ones. A validator of `RoadmapBrainConfig` refuses `tier_timeout_seconds >= server_budget_seconds` and `embed_timeout_seconds >= server_budget_seconds`.

### 6. Other reads

- `show` takes `item:<n>`, `entry:<id>` and `proposal:<id>`. An unknown id and an unreadable id give the same `not found`, with the same text and the same exit code.
- `list` pages readable entries by scope, client and cursor. With `client=self` and the fields `identifier,rev,state`, it also returns the deny records of the client. #9696 uses it.
- `digest` takes `repo`, `harness` and `max_chars` (at most 8,000). It returns the entries of the client whose provenance names another harness, sorted by kind priority and then recency. It holds no job entry and no curator entry. Each line carries `entry:<id>`.
- Each command keeps `--json` and `--dry-run`. A dry run makes no request.

## Rejected alternatives

- **Add the role `brain` to `mcp-server`.** Rejected by ADR 0072: that pod holds Argo CD and Grafana tokens.
- **A thread pool with a future timeout only.** A future timeout cannot stop a stalled socket. The limit goes to the client.
- **A stored vector for each entry.** The dense arm embeds at load time through the existing caches. No new store and no vector in the entry.
- **Split into a visibility change and a tier change.** The two share the same tests and the same caller table, and neither is useful alone.
