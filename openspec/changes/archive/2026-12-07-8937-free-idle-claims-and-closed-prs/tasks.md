# Tasks

## 1. Store & Claim Records

- [x] 1.1 Add `ClaimRecordKey.AT`, `ClosedPull`, `BranchHead`, and `closed_pulls` / `branch_heads` / `commit_at` / `delete_branch` to `RoadmapStore`, `GitHubRoadmapStore`, `InMemoryRoadmapStore`, and `GitHubFake`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `tests/support/fakes/roadmap_store.py`, `tests/support/fakes/github_repository.py`.
- [x] 1.2 Record `claim.at` on agent claims and restore `New` in `released_facts` when `claim.replaced_status` is `New` with no active Job or open pull request. Changes: `src/devops_cli/roadmap/pull_status.py`, `src/devops_cli/roadmap/claim.py`, `tests/roadmap/test_roadmap_claim.py`.

## 2. Delivery Status Sync & Idle Claim Recovery

- [x] 2.1 Add `owns_sync_status`, `pull_open` support in `facts_of` / `sync_status` / `sync_statuses`, and closed unmerged delivery PR status sync in `watch_row`. Changes: `src/devops_cli/roadmap/status_sync.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/test_roadmap_status_sync.py`, `tests/roadmap/test_roadmap_watch_row.py`.
- [x] 2.2 Implement `recover_idle_claims`, integrate with `recover_checkouts`, add `recover_requests`, and expose reads in `devops roadmap step recover --dry-run`. Changes: `src/devops_cli/roadmap/checkout.py`, `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/commands/roadmap_step_recover.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, `tests/roadmap/test_roadmap_idle_claims.py`.

## 3. Documentation & Verification

- [x] 3.1 Update `docs/ROADMAP_WORKFLOW.md` and regenerate `docs/CLI_REFERENCE.md`. Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/CLI_REFERENCE.md`.
- [x] 3.2 Run tests, lint, docs check, and strict OpenSpec validation.
