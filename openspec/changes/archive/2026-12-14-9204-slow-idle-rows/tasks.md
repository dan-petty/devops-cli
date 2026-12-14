## 1. Implementation
- [x] Exclude `selection.waiting` from `RefinePlan.queue` in `src/devops_cli/roadmap/refine/refine.py`
- [x] Inherit `RowCadenceConfig` in `RoadmapImplementConfig` with `DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES`
- [x] Use `cadence=attrgetter("implement")` and return `queue=len(result.created) + int(result.waiting)` in `src/devops_cli/roadmap/run.py`
- [x] Configure 30/7/1 cadences for `refine`, `implement`, and `open` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`

## 2. Docs, Tests, and Verification
- [x] Update `docs/CLUSTER.md` items 16 and 23 and instrument descriptions in `src/devops_cli/telemetry/instruments.py`
- [x] Regenerate docs with `uv run devops docs generate`
- [x] Add `tests/roadmap/test_roadmap_refine_queue_waiting.py` and `tests/roadmap/implement/test_roadmap_implement_cadence_backlog.py`, and update cadence & config declaration tests
- [x] Archive OpenSpec change and pass all quality gates
