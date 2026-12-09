# Tasks

## 1. Classify a storage-limit eviction of a stage pod

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/k8s/cluster_job_api.py`. Changes: `tests/roadmap/stage/test_roadmap_stage_submit.py`, `src/devops_cli/roadmap/stage/stage_submit.py`, `src/devops_cli/roadmap/checkout.py`.

- [x] 1.1 Tests for a storage-limit eviction and for a node-pressure eviction fail first.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_submit.py -q -k eviction`
- [x] 1.2 `_free_stale_unit` passes the pods, and `_failure_of` gives `limit_reached` to a storage-limit eviction.
  - Verification: `$ uv run pytest tests/roadmap/stage tests/roadmap/test_checkout_recovery.py -q`

## 2. Documents

- [x] 2.1 The spec, `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md` and `docs/roadmap/job-success.md` name the storage-limit end.
  - Verification: `$ uv run devops docs check`
