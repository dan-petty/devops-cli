# Proposal: #11075

## Why
Each ingest of a repository writes `head`, `branch` and `visibility` onto each point of that repository. On 2026-12-22 this `set_payload` took 31 to 60 s in 8 of 12 hours with an ingest, and reads waited for it. An ingest of one changed file must not write each point (#11075).

## What Changes
- The metadata of the Qdrant collection holds the state of each project: `{<project_name>: {head, branch}}`. No point gets `head` or `branch`.
- A pass sends one `set_payload` that matches only the points with another `visibility`. When each label is correct, it writes no point.
- `set_payload` sends a write again when Qdrant answers `wait_timeout`, and raises when the last attempt is not finished.
- `index_workspace` removes the recorded state before it stores a point, so a run that stops midway leaves no head that a later pass skips.
- The cleanup of a removed repository removes its state and its points, also when only the state is left.
- `points_intact` also uses the recorded head, because the data folder of each ingest pod is new and empty.
- `devops ai rag drift --auto-sync` reads the visibility from a point. A project that only `devops ai rag index` indexes has no recorded state.

## Capabilities
- `rag-ingest` (modified): the place of the state, the rewrite of the visibility, the unfinished write, the cleanup.
- `rag-drift` (modified): the source of the visibility of an auto-sync.

## Impact
The change fits one pull request. The first pass after the release finds no recorded state. It compares the content hash of each file and embeds no unchanged file. The fields `head` and `branch` on older points stay and have no reader.

## Feasibility
Checked on 2026-12-22 on a scratch Qdrant 1.21.0 with qdrant-client 1.20.1 and 1.21.0:
- `update_collection(metadata=...)` sends one `PATCH` that took 3 to 5 ms on 5 points. It replaces the value of a top-level key whole, keeps the other keys, and removes a key with a null.
- `ingest_repository` ran on a local repository of 5 files, each time with a new data folder. A pass with one changed file sent 1 embedding and one `set_payload` that matched no point.
- The same store then held 300,005 public points, and the server limit was 1 s. The pass at `private` got `wait_timeout`, sent the write again and returned with 0 public points.

## Existing Tool Considered
Qdrant itself covers the need: its collection metadata is a store for data of the application. The change adds no tool and no store. It deletes the write of the state onto each point.
