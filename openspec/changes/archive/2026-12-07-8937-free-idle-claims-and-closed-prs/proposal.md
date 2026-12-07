# Proposal: Free idle agent claims and closed delivery statuses (#8937)

## Why

An idle `owner/agent` claim or a job-recorded `status/in-progress` / `status/in-review` left after an unmerged delivery pull request closes can hold a roadmap Item indefinitely. Previously, no job released idle agent claims or deleted branches pinned to closed unmerged pull requests, `sync_status` only updated `Ready` and `Planned` items, and `released_facts` did not restore `status/new` when `claim.replaced_status` held `New`.

## What Changes

1. **Idle `owner/agent` claim recovery & stale branch deletion (`checkout.py`, `request_plan.py`, `commands/roadmap_step_recover.py`):**
   - `recover_checkouts` / `recover_idle_claims` releases up to 20 (`CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES`) `owner/agent` claims per run when no open pull request names the Item, no runner Job holds it, the claim age (`claim.at`, or newest `owner/agent` label event fallback) exceeds `CONST_ROADMAP_INBOX_CLAIM_DAYS`, and no branch naming the Item has a commit newer than the limit.
   - Each released claim goes through `apply_claim`, deletes any branch whose head SHA matches a closed unmerged pull request (keeping all other branches), and posts one comment naming the claim time, last pull request with close time, and each branch with its commit time and disposition.
   - `devops roadmap step recover --dry-run` makes 0 HTTP requests and lists the reads of both check-out and idle-claim recovery (`recover_requests`).
2. **Closed unmerged delivery pull request status sync (`status_sync.py`, `watch_row.py`):**
   - `owns_sync_status` allows `sync_status` and `sync_statuses` to move job-recorded, unowned, non-Job `In Progress` / `In Review` items back to `Ready` or `Planned` when no open pull request names the Item, leaving `owns_status` unchanged for refine.
   - `watch_row` applies the same status sync when a delivery pull request closes unmerged.
3. **Release restores `New` (`claim.py`, `pull_status.py`):**
   - `set_claimed_status` and `apply_claim` record `claim.at`; `released_facts` sets `needs_refine=True` when `claim.replaced_status` is `New` with no active Job or open pull request.
4. **Docs and specs:**
   - Update `docs/ROADMAP_WORKFLOW.md`, `HELP.roadmap.release` (regenerated into `docs/CLI_REFERENCE.md`), and the `roadmap-checkout-recovery`, `roadmap-item-claim`, and `roadmap-inbox` specifications.
