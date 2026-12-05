# Design

## Decisions
- Evaluate open blockers in one reverse topological pass using `graphlib.TopologicalSorter`, stopping with exit status 1 and a JSON typed-stop line (`error_class="cycle"`) and zero writes if a cycle exists.
- Write `ItemField.PRIORITY` and `inherit.source` / `inherit.at` through `RoadmapStore.set_field`, followed by one comment naming each contributing source item. Do not write Status, Owner, Value, Effort, or supervise resources.
- Emit `ROADMAP_P0_INFLOW_TOTAL` with `{"source": "inherit"}` on each raise to `P0-Critical`.

## Rejected alternatives
- Separate Kubernetes Lease or repeating writes across multiple sweeps: extra API requests and slower convergence across chains.
- Storing suppression in Valkey: non-durable across cache clears.
