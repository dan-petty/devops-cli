# Design: Free idle agent claims and closed delivery statuses (#8937)

## Context

Roadmap item state lives in GitHub labels and the hidden JSON job record (`ADR 0042`). Refine relies on `owns_status(item)` returning true only for `Ready` and `Planned`.

## Decisions

- **Store extensions (`RoadmapStore` / `GitHubRoadmapStore` / `InMemoryRoadmapStore`):**
  - `ClaimRecordKey.AT = "claim.at"` written at claim time (with fallback to `label_changes(number)` for legacy claims).
  - `closed_pulls()`, `branch_heads()`, `commit_at(sha)`, and `delete_branch(name)` enable `recover_idle_claims` to operate uniformly across both store adapters without requiring a local git clone inside the `recover` poll pod.
- **Keep `owns_status` untouched; add `owns_sync_status`:**
  - `owns_sync_status` covers `owns_status` plus open `In Progress` / `In Review` items whose `Status` label matches `job_record["Status"]`, with `owner is None`, `not job_holds(item)`, and no open pull request. `sync_status` skips `_DELIVERY_STATUSES` whenever `facts.pull_open` is true so `In Review` never regresses to `In Progress` while another pull request is open.
- **Branch deletion safety:**
  - Only delete a remote branch when its head SHA equals the head SHA of a closed **unmerged** pull request (`refs/pull/<n>/head` retains the commits). All other branches stay and are listed in the issue comment.
- **Batch cap:**
  - Release at most `CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES` (20) idle claims per run (`SECURITY.md`).
