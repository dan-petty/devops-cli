# Proposal: #11075

## Why
Each ingest of a repository writes `head`, `branch` and `visibility` onto each point of that repository. On 2026-12-22 this `set_payload` took 31 to 60 s in 8 of 12 hours with an ingest, and reads waited for it. An ingest of one changed file must not write each point (#11075).

## What Changes
- The metadata of the Qdrant collection holds the state of each project: `{<project_name>: {head, branch, visibility}}`. No point gets `head` or `branch`.
- A pass rewrites `visibility` on the points only when the recorded value is another one or absent. It removes the recorded value before the rewrite and records the new one after it.
- `index_workspace` removes the recorded visibility before it writes points with another one, so `devops ai rag index` cannot leave a false record.
- The cleanup of a removed repository and the purge before a full index remove the state before the points.
- `points_intact` also uses the recorded head, because the data folder of each ingest pod is new and empty.
- `devops ai rag drift --auto-sync` reads the visibility from a point. A project that only `devops ai rag index` indexes has no recorded state.

## Capabilities
- `rag-ingest` (modified): the place of the state, the rule for the rewrite of the visibility, the cleanup.
- `rag-drift` (modified): the source of the visibility of an auto-sync.

## Impact
The change fits one pull request. The first pass after the release finds no recorded state. It rewrites the visibility of each repository once and compares the content hash of each file, and it embeds no unchanged file. The fields `head` and `branch` on older points stay and have no reader.

## Feasibility
Checked on 2026-12-22 on a scratch Qdrant 1.21.0 with qdrant-client 1.20.1:
- `update_collection(metadata=...)` sends one `PATCH` that took 3 to 5 ms on 5 points. It replaces the value of a top-level key whole, keeps the other keys, and removes a key with a null.
- `ingest_repository` ran twice on a local repository with one changed file between the runs. The second pass sent 0 `set_payload` requests, 1 `PATCH` and 1 embedding. All 5 points kept `public`.
- A rewrite to `public` that failed after 1 of 5 points left no recorded visibility. The next pass, at `private`, gave 5 private points.

## Existing Tool Considered
Qdrant itself covers the need: its collection metadata is a store for data of the application. The change adds no tool and no store. It deletes the write of the state onto each point.
