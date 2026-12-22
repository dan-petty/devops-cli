# Design

## Decisions

### 1. One object for each project in the collection metadata
Qdrant merges metadata by top-level key, so a write for one project cannot change the object of another. `write_project_state` always sends the whole object. The state lives and goes with the collection: `devops ai rag clear` removes both.

### 2. A recorded visibility holds for each point
The search filter reads `visibility` on the point, so the record is only a claim about the points. Each writer keeps the claim true. It removes the claim before a write that can make it false, and only `update_points_visibility` and the end of a pass record it. A pass that finds no claim rewrites the points. So a stop at any place costs at most one more rewrite.

### 3. The state goes before the points
`delete_project` removes the state first. If the delete of the points then fails, the cleanup still finds the project by its points. In the other order, a recorded head with no point could stay, and a pass in a new data folder would skip the repository.

### 4. `points_intact` reads the recorded head
The volumes of the ingest pod in `k8s/devops/workflowtemplate-rag-ingest.yaml` are `emptyDir`, so a pass has no counts file. The state no longer goes away with the points. The recorded head is then the only sign that the project had points.

### 5. Drift reads a point
`devops ai rag index` writes points and no state. `tests/ai/rag/test_index_drift.py` holds a public workstation project that an auto-sync must keep public. A read of the state would make its new points private.

## Rejected alternatives

- **One state point for each project.** Each search, count and facet would need a filter that leaves these points out, and a point needs a vector. The metadata has neither cost.
- **Drift reads the recorded state.** `test_auto_sync_keeps_the_public_visibility_that_the_store_holds` fails, because `index_workspace` records nothing.
- **Record the new visibility first.** A rewrite that then stops leaves a false record, and the next pass skips the points that still hold `public`.
- **A reader of `head` and `branch` on older points.** The pass compares content hashes, so one pass with no recorded state embeds only changed files.

## Limits

- `devops ai rag index` and an ingest pass of the same project at the same time are not serialized. An index run that writes points with another visibility while the pass records its own can leave a false record until the visibility changes again. The mutex `rag-ingest` covers only the ingest Workflows.
