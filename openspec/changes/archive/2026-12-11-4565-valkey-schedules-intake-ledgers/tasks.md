# Tasks: Keep Schedules, Intake, and Ledgers in Valkey (#4565)

## 1. Valkey stores and ACL patterns

- [x] 1.1 Implement `ScheduleStore`, `IntakeRecordStore`, `ReleaseLedgerStore`, and failure/consecutive Valkey helpers in `src/devops_cli/roadmap/state_stores.py`.
- [x] 1.2 Persist pending placements and `placed` flags in `IntakeRecord` and replay unplaced entries before calling the intake model.
- [x] 1.3 Wire Valkey stores into `run.py`, `release_comments.py`, and `consecutive_failures.py`, removing due marks and old file helpers from `run.py`.
- [x] 1.4 Update `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` in `src/devops_cli/k8s/cluster_secrets.py` and add unit tests in `tests/roadmap/test_roadmap_state_stores.py`.

## 2. Live cluster secret rotation

- [x] 2.1 Plan, rotate, and re-plan `devops/valkey-roadmap-auth` (`users.acl`) on `homelab-k3s` and verify pods with an independent second agent.
