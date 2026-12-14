# Design: #9735 — Head-bound pull request review records

## Context

- `src/devops_cli/roadmap/stores/comment_registry.py` and `job_comments.py` provide one shared registry and idempotent `post_client_job_comment` writer for PR and issue comments.
- `src/devops_cli/ai/personas/__init__.py` defines the six `Persona` lenses (`devsecops`, `architect`, `pm`, `auditor`, `qa`, `challenger`).

## Decisions

1. **Issue comments through the shared comment registry.** Register `CommentJob.PR_REVIEW_RECORD` as a `CommentKind.STATE` comment keyed by `<head>:<lens>`. Repeating a write from the same login skips duplicate POSTs and updates in place on content changes.
2. **Structured hidden payload plus readable Markdown.** Render head, verdict, lens, and verification commands as Markdown and embed a canonical JSON comment (`<!-- devops-pr-review-record {...} -->`) for lossless offline parsing.
3. **Current-head filtering and stale marking.** `read_pr_review_records` fetches the pull request head SHA via `GitHubClient.get_pull`, partitions parsed records into `records` (matching current head) and `stale_records` (head mismatch, `stale=True`), and computes sorted distinct `clean_lenses` and `clean_lens_count`.
4. **Persona enum validation.** Restrict `--lens` to the six `Persona` values and `--verdict` to `clean` or `defects`.
