# Proposal: #11133

## Why
After #10978 moved roadmap rows from the `router` Valkey user to `sweep`, `sweep` had no right to access `sched`, `release`, `item`, `items`, `run`, or `runs` (and no `+rename`). `roadmap-sweep` and `roadmap-metrics` logged about 29,000 `No permissions to access a key` errors a day, fell back to disk for schedule/release records, and lost run and item record writes.

## What Changes
Grant the `sweep` user in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` read and write access to `roadmap:v1:sched:*`, `release:*`, `item:*`, `items:*`, `run:*`, and `runs:*`, plus `+rename` after `-@dangerous`. Update `docs/CLUSTER.md`, add ACL and contract tests, and re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against `valkey:9.2.2-alpine`.

## Capabilities
- `valkey-roadmap-acl`: read and write rights for the `sweep` user on roadmap state keys.

## Impact
`roadmap-sweep` and `roadmap-metrics` write schedule, release, item, and run records to `valkey-roadmap` without permission errors. Pushing `devops/valkey-roadmap-auth` with `--rotate` updates `users.acl` and restarts `valkey-roadmap` and `roadmap-service`.

## Feasibility
Confirmed in `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/roadmap/state_stores.py`, `src/devops_cli/roadmap/run_record.py`, and `src/devops_cli/roadmap/stores/item_read_model.py`, plus live `--plan` output showing only `users.acl` differs.

## Existing Tool Considered
Uses the existing Valkey ACL template and contract recording fixture. No new tool is needed.
