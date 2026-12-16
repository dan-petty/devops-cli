# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the records, the counts and the routes
  - Verification: `$ uv run pytest tests/roadmap/test_run_record.py tests/roadmap/phases/test_run_counts.py tests/server/test_roadmap_api_runs.py`
- [x] 1.2 Write the start and the end of each record, and the termination message
  - Verification: `$ uv run pytest tests/roadmap tests/server tests/k8s`
- [x] 1.3 Serve the 2 run routes and add the ACL patterns
  - Verification: `$ uv run pytest tests/server tests/security tests/valkey`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` and the OpenAPI snapshot
  - Verification: `$ uv run pytest tests/server/test_roadmap_api.py`

## 3. Cluster

- [x] 3.1 Plan the push of `devops/valkey-roadmap-auth` from this branch: only `users.acl` changes. The push itself is a step before the merge, which the pull request body names.
  - Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --rotate --plan`
