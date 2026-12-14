## MODIFIED Requirements

### Requirement: valkey-roadmap keeps its data on disk and evicts no key
The settings of the store SHALL set `save 3600 1`, `stop-writes-on-bgsave-error no`, `appendonly yes`, `appendfsync everysec` and `maxmemory-policy noeviction`. The claim of the store SHALL request 2Gi of the storage class `local-path`, and the pod SHALL have the required node affinity that keeps it off a control-plane node.

#### Scenario: The live settings
- **WHEN** after the merge an agent runs `uv run devops k8s valkey-roadmap-check --only appendonly`, and reads `kubectl -n devops get pvc valkey-data-roadmap`
- **THEN** the row `appendonly` passes as the user `metrics` in the Job of CronJob `valkey-roadmap-check`, the claim is bound with 2Gi, and no password is in a command line or in the output

#### Scenario: A failed snapshot refuses no write
- **WHEN** a Valkey server loads `k8s/devops/valkey-roadmap/valkey.conf`, a background snapshot fails with `rdb_last_bgsave_status:err`, and a client sends `SET proof 2`
- **THEN** the write succeeds with `OK`

#### Scenario: Live store holds a fresh dump after the release
- **WHEN** after the release is live in homelab an agent runs `uv run devops k8s valkey-roadmap-check --only appendonly --only shared-window`, reads the `redis_rdb_*` label sets, queries `redis_rdb_last_bgsave_status` and `time() - redis_rdb_last_save_timestamp_seconds`, and reads the mtime of `/data/dump.rdb` in `deploy/valkey-roadmap`
- **THEN** the check exits 0, `redis_rdb_last_bgsave_status` returns `1`, and both the Prometheus age query and the `/data/dump.rdb` age are below `7200` seconds
