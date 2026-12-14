# Proposal: valkey-roadmap writes an hourly RDB snapshot (#9685)

## Why

`k8s/devops/valkey-roadmap/valkey.conf` sets `save ""`, so `valkey-roadmap` writes no `/data/dump.rdb`. The daily 03:00 UTC k8up copy then reads only the append-only files while Valkey appends to them. ADR 0072 requires hourly snapshots for the shared project brain store without blocking coordination writes on a failed background snapshot.

## What Changes

- Set `save 3600 1` and `stop-writes-on-bgsave-error no` in `k8s/devops/valkey-roadmap/valkey.conf` and update its comments.
- Document the hourly snapshot, failed-snapshot write rule, ~25 h write RPO, and Valkey 9.0 rollback floor in `docs/CLUSTER.md`.
- Update `openspec/specs/roadmap-state/store/spec.md` with the new snapshot settings and scenarios.
