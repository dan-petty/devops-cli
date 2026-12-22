# Proposal: #4603

## Why
When a repository leaves `service.repos`, its `valkey-roadmap` keys and clone folder remain with no owner. ADR 0022 assigns cleanup to the reconcile sweep after a 7-day wait so a configuration typo cannot delete plan records.

## What Changes
- Add `absent_repo_waiting_key` and `cleanup_absent_repositories` in `src/devops_cli/roadmap/sweep.py` to track absent repositories in `roadmap:v1:absent:<sha256>`, clear waiting keys when a repository returns, wait 7 days, de-duplicate `SCAN MATCH` results across both `RepoRef.valkey_patterns`, `UNLINK` unique keys once, delete `<data>/roadmap/repos/<owner>/<name>/clone/`, log exactly one INFO line per cleanup, and update the `roadmap_absent_repositories` gauge.
- Register `CONST_ROADMAP_ABSENT_REPOSITORIES = "roadmap_absent_repositories"` in `src/devops_cli/config/constants.py` and `src/devops_cli/telemetry/instruments.py`.
- Remove the unused `off_repos` cleanup path (`_delete_off_repo_keys`, `off_repos` parameter, `deleted_off_repo` field) from `brain_upkeep.py` and `brain_audit.py`.

## Capabilities
- `roadmap-state/store`: sweep-owned 7-day cleanup for removed repositories.

## Impact
- Prevents orphaned `valkey-roadmap` keys and clone folders while protecting against short config typos.
- Leaves `valkey-devops` to its TTLs.

## Feasibility
Confirmed against HEAD: `RepoRef.valkey_patterns` and `sweep_clone_path` exist, `brain_upkeep.run_repair` had no caller passing `off_repos`.

## Existing Tool Considered
Valkey `SCAN MATCH` and `UNLINK` via `valkey-py` (in-use).
