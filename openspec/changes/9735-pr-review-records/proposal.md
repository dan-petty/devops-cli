# Proposal: #9735 — Record each clean review on the PR with its head

## Why

A review of a Service pull request leaves no structured record on the pull request, so neither a person nor a merge gate can verify which head SHA was reviewed, what verdict was reached, which review lens was used, or how many distinct clean lenses agreed.

## What Changes

- Register `CommentJob.PR_REVIEW_RECORD` (`<!-- devops pr review-record -->`) in `src/devops_cli/roadmap/stores/comment_registry.py` and `src/devops_cli/config/constants.py`.
- Add `src/devops_cli/github/review_records.py` with `ReviewVerdict`, `ReviewRecord`, `ReviewRecordsSummary`, `format_review_record_body`, `parse_review_record`, `record_pr_review`, `read_pr_review_records`, and dry-run request plans.
- Add `devops pr review-record` and `devops pr review-records` to `src/devops_cli/commands/pr.py` using the existing GitHub session (`GitHubClient`) and the six `Persona` lenses (`devsecops`, `architect`, `pm`, `auditor`, `qa`, `challenger`).
- Add offline tests in `tests/github/test_review_records.py` and `tests/commands/test_pr_review_record.py` and regenerate `docs/commands/pr.md` and `docs/CLI_REFERENCE.md`.

## Capabilities

### New Capabilities

- `pr-review-records`: records head-bound, per-lens pull request review verdicts through the shared job-comment registry and reads current-head records with stale detection and distinct clean lens counts.
