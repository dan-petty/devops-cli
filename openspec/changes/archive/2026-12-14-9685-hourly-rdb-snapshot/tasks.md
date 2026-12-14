## Tasks

- [x] 1. Set `save 3600 1`, `stop-writes-on-bgsave-error no`, and updated comments in `k8s/devops/valkey-roadmap/valkey.conf`.
- [x] 2. Update the `valkey-roadmap` Data section in `docs/CLUSTER.md` with the hourly snapshot, write rule, RPO, and Valkey 9.0 rollback floor.
- [x] 3. Update `roadmap-state/store` spec and validate with `openspec`, `kubeconform`, `kube-linter`, `docs-check`, and `rumdl-check`.
- [x] 4. Run scratch Valkey container proof for `CONFIG GET`, `SAVE`, and failed `BGSAVE` with and without `stop-writes-on-bgsave-error yes`.
