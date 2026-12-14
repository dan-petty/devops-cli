# Tasks

## 1. Behavior

- [x] 1.1 Write the test: a live key with no row that `devops-cli` owns alone restarts the workloads. Make `FakeCluster` leave `managedFields` out unless the argv has `--show-managed-fields`, and see the test fail.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k no_row_writes`
- [x] 1.2 Add `--show-managed-fields` to `_secret_args`, and list it in the dry-run tests.
  - Verification: `$ uv run pytest -q -n 4 tests/k8s tests/commands/k8s`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
