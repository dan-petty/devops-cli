# Design

## Decisions
- **Fingerprint marker format**: `<!-- devops-finding-issue: v1 job=<job> check=<check> key=<sha256> findings=<sha256> misses=<n> -->` where `key` hashes `(repo, check, key)` and `findings` hashes sorted normalized findings (capped at 20 per issue).
- **One bounded search per run**: Use `GitHubClient.search_issue_bodies(repo, CONST_ROADMAP_FINDING_ISSUE_MARKER)` (paced session) and filter closed issues older than 30 days using optional `closed_at` on `IssueSearchHit`.
- **Two-clean-run closure**: Missing keys in open issues of the active job increment `misses` (`0 -> 1`) on first miss and post a commit-naming comment + close (`completed`) when `misses >= 1`.
- **Not-planned retention**: `not_planned` issues keep `closed` state on unchanged hash (0 edits) and update body once without reopening when hash changes.
- **Deterministic caps**: Base cap 3 per run, +3 if any marked issue of the job closed as `completed` after `last_run`, bounded by `10 - created_in_last_7_days`.

## Rejected alternatives
- **State in Valkey cache**: Rejected per ADR 0001; GitHub issue bodies retain the authoritative miss counter and hashes.
- **Rewiring review/research/Trivy filers in this change**: Deferred to follow-up items so each subsystem changes independently.
