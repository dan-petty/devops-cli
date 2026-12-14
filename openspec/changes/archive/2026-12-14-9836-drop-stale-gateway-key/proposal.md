# Change: Name Removed Live Keys in Cluster Secret Push Output

## Why

Server-side apply deletes a live Secret key that `devops-cli` owns alone when its row is removed from the secret table, and restarts the workloads of that Secret. Previously, `secret_line` listed only table rows, so `--plan` and push output showed `unchanged` for every row alongside a workload restart with no visible cause.

## What Changes

- Add `SecretPlan.removed_keys()` returning the sorted owned live keys absent from desired data and not owned by another field manager.
- Use `SecretPlan.removed_keys()` in `SecretPlan.changed()`.
- Include `<key> (no row) would remove` (in `--plan`) and `<key> (no row) removed` (in push output) in `secret_line`, with no secret value printed.

## Impact

- Affected spec: `cluster-secret-keys`.
- Affected code: `src/devops_cli/k8s/secret_push.py`.
- Affected tests: `tests/k8s/test_cluster_secret_push.py`.
