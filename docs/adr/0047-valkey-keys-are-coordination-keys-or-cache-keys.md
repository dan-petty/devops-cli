---
status: accepted
date: 2026-12-03
decision-makers: [owner]
issue: 5245
tracker: 5233
supersedes: ["0021"]
amends: ["0023"]
amended-by: ["0068", "0069"]
body-hash: 8a1ce1505dd6ac8d5f326cf610dcc0ee8aa527f2eb03af4b7670fe097e71230a
---

# Valkey keys are coordination keys or cache keys

## Context and Problem Statement

ADR 0021 moved the shared state of the roadmap jobs to Valkey. It has five amendments and 13 facts out of date, so `docs/adr/README.md` asks for a supersession. This record, ADR 0048 and ADR 0049 supersede it together. This record keeps the rules of the shared state and the request budget.

ADR 0021 does not say which keys fail closed, and ADR 0023 keeps a hidden-block copy of each derived insight. On 2026-11-12 the owner chose Valkey AOF, a k8up backup and one tested restore, with no hidden blocks (decision 6 of #5233).

## Decision Drivers

- When a shared cap falls back to a local copy, each of N pods can pass the cap.
- A lost cache costs requests or time, never a decision.

## Considered Options

- **Two key classes: coordination keys fail closed, cache keys fall back**: chosen.
- **Every key falls back to the local tier**: rejected, because each of N pods then passes the shared caps.
- **Every key fails closed**: rejected, because an outage then stops the alternatives check.
- **Hidden-block copies of the insights in tracker comments**: rejected, because AOF and a tested restore need no parser.
- **`valkey-devops` or `valkey-runs` for the state**: rejected, because the first evicts keys, and any source reaches the second on a NodePort.
- **A Kubernetes Lease for each lock**: rejected, because each renewal is an API write.
- **A hand-built Lua window with a 304 refund**: rejected, because `limits` also covers the secondary limits.
- **A lock as the only guard of a job record**: rejected, because GitHub gives no fence.
- **One shared installation token**: rejected, because each pod then holds a token for each repository.
- **Clones, the image or the uv cache in Valkey**: rejected, because bulk files belong on a node or a volume.
- **All shared state in Valkey before a job leaves the Service pod**: rejected, because stage runs as a Job with no shared store (#4559).
- **A shared store of GitHub answers**: deferred until a new installation token gets 304 for the ETag of another token.

## Decision Outcome

Chosen option: "Two key classes: coordination keys fail closed, cache keys fall back", because a coordination key guards a cap and a cache key holds only a copy.

### Key classes

- **A coordination key** is a key whose loss lets pods pass a cap or run one unit two times: a request window, a hold (the GraphQL reset or the identity halt), a lock, or a ledger that counts attempts. When `valkey-roadmap` does not answer, coordination keys fail closed with exit 75: the pod starts no round, waits at most 60 seconds, and the engine runs it again. The router still accepts deliveries.
- **A cache key** holds a copy that GitHub or a source can give again: the delivery ids, the schedules, the listing snapshot, tool facts, the brain index, plan records and refused replies. When Valkey does not answer, cache keys fall back to the local tier (ADR 0023 section 2). A failed write is a later miss, never a job error.

### Rules of the shared state

1. Valkey holds coordination keys and cache keys, and never the only copy of a decision. It holds no due mark (ADR 0049).
2. A job reads GitHub before it writes GitHub. When Valkey and GitHub do not agree, GitHub wins.
3. A lock does not close the window of a lost update, so each write of a job record reads the record back and writes again when its mark is missing.
4. A job that can post two times reads its marker before it posts.
5. Each key has a TTL, or one owner that deletes it.
6. No credential goes into Valkey. Each pod makes its own installation token.
7. Each key name has a schema version (ADR 0022 section 5), and no code reads two versions.
8. A sentinel key shows that the store kept its data. When it is missing, coordination keys fail closed and an alert fires, and cache keys are a miss.

`valkey-roadmap` keeps its data with AOF and evicts no key. `valkey-devops` stays the cache that can evict keys. Secrets, clones, the image, the uv cache and the AI spend ledger stay out of Valkey.

### Derived insights (amends ADR 0023 sections 3 and 4)

The insights, scores and area verdicts of the brain keep their durable copy in `valkey-roadmap`: Valkey AOF and a k8up backup with one tested restore. No hidden-block format is built, and the run comments hold no copy. One tested restore is a precondition for brain-weekly in mode `on`. Person decisions stay on GitHub. A brain task is due by `due_jobs`, not by a due mark.

### Request budget and replicas

All pods of one App installation share the moving windows of the open library `limits`, with Valkey storage: the self-cap of an hour (`service.github_requests_per_hour`), and 80 a minute and 500 an hour for requests that make content. A pod checks the window before it takes a slot or a lock. Near the cap, the sweep skips the jobs that are not urgent.

A job leaves the Service pod only when its requests count in the shared budget. The implement and stage Jobs left before the shared window, and #4563 moves them into it.

The router runs more than one replica only when it holds no volume and no state (#4575).

### Consequences

- Good, because an outage of `valkey-roadmap` stops only new rounds, and each read falls back.
- Bad, because the backup and its tested restore come before brain-weekly runs in mode `on`.

### Confirmation

`tests/valkey/test_roadmap_state_tier.py` and `tests/roadmap/test_brain_sync.py` show that a cache key falls back. The test of exit 75 for a coordination key comes with #4563.

## More Information

The patterns ST1 to ST3, CL4 and BG1 of [the service patterns](../SERVICE_PATTERNS.md). The plans of #4563, #4564, #4565 and #4687 follow this record.

## Status History

2026-12-03: Supersedes ADR 0021 together with ADR 0048 and ADR 0049, and amends ADR 0023 sections 3 and 4 (#5245).

2026-12-04: Fact out of date: section Key classes, the stage plan record is gone, so no plan record is a cache key (#8332).

2026-12-08: Fact out of date: section Derived insights, no brain task is due by `due_jobs`; `brain-daily` runs on its schedule at 02:30 UTC each day, and one run a day keeps the weekly spend bound (#6596).

2026-12-12: Amended by ADR 0068, sections Rules of the shared state and Consequences.

2026-12-12: Amended by ADR 0069, section Request budget and replicas.

2026-12-25: Fact out of date: section Request budget and replicas. The self-cap of an hour is not one window. Each rate-limit resource of GitHub (`core`, `graphql`, `search`) has its own window with that limit, because GitHub has a limit for each (#11446).
