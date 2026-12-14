# Tasks

## 1. Behavior

- [x] 1.1 Make `FakeCluster` leave `managedFields` out unless the argv has `--show-managed-fields`, and see the restart test of the token keys fail.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k never_adopt_a_live`
- [x] 1.2 Add `--show-managed-fields` to `_secret_args`, and list it in the dry-run tests.
  - Verification: `$ uv run pytest -q -n 4 tests/k8s tests/commands/k8s`
