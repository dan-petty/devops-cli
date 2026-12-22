# Design

## Decisions

### 1. One object for each project in the collection metadata
Qdrant merges metadata by top-level key, so a write for one project cannot change the object of another. `write_project_state` always sends the whole object. The state lives and goes with the collection: `devops ai rag clear` removes both.

### 2. The points are the only record of the visibility
The search filter reads `visibility` on the point. Each pass sends one `set_payload` whose filter matches the points of the repository that do not hold the value. No second record can then be false, and a pass repairs the points of a stopped rewrite or of an index run with another visibility. On a scratch Qdrant 1.21.0 with 200,000 points, a write that matches no point took 5 to 60 ms.

The pass sends the write and does not count first. A count can read 0 while an older write to `public` still waits in the queue of Qdrant. A write goes behind it.

### 3. A write that is not finished is sent again
At its limit of 60 s Qdrant answers HTTP 200 with the status `wait_timeout`, and the write goes on in the server. `set_payload` raises a `TimeoutError` for that status, so `_execute_with_retry` sends the write again. The second write waits behind the first one and finds almost no point to change.

### 4. A run removes the state before it stores a point
`index_workspace` removes the recorded head, and the pass records it again at the end. With the old head in place, a pass that stops midway and a branch that goes back to that head would give a skip with files missing.

### 5. `points_intact` reads the recorded head
The volumes of the ingest pod in `k8s/devops/workflowtemplate-rag-ingest.yaml` are `emptyDir`, so a pass has no counts file. The state no longer goes away with the points. The recorded head is then the only sign that the project had points.

### 6. Drift reads a point
`devops ai rag index` writes points and no state. `tests/ai/rag/test_index_drift.py` holds a public workstation project that an auto-sync must keep public. A read of the state would make its new points private.

## Rejected alternatives

- **One state point for each project.** Each search, count and facet would need a filter that leaves these points out, and a point needs a vector. The metadata has neither cost.
- **Drift reads the recorded state.** `test_auto_sync_keeps_the_public_visibility_that_the_store_holds` fails, because `index_workspace` records nothing.
- **Record the visibility in the metadata too.** The record is a second claim about the points. Each writer must then keep it true, and an index run beside a pass can make it false for good.
- **A reader of `head` and `branch` on older points.** The pass compares content hashes, so one pass with no recorded state embeds only changed files.

## Limits

- `devops ai rag index` and an ingest pass of the same project at the same time are not serialized. Such a run can store points with an older visibility after the rewrite of the pass. The next pass repairs them. The mutex `rag-ingest` covers only the ingest Workflows.
