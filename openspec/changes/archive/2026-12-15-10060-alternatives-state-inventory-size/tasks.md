# Tasks

## 1. Behavior

- [x] 1.1 Write failing test reproducing `state.json` exceeding `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` with a >1 MiB `k8s/` tree
  - Verification: `uv run pytest tests/roadmap/test_roadmap_alternatives_publish.py -k test_prepare_and_publish_stay_under_state_limit_with_large_deployed_tree`
- [x] 1.2 Extract deployed slugs and installed packages on `Inventory` and serialize them in `SerializedInventory` instead of raw `deployed` text
  - Verification: `uv run pytest tests/roadmap/test_roadmap_alternatives_publish.py tests/roadmap/test_roadmap_alternatives_project_facts.py tests/roadmap/test_roadmap_alternatives_pod.py`
