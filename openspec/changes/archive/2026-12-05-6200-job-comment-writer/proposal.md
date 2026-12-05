# Proposal: #6200

## Why
Job comments are posted from many call sites (`store.comment`, `client.comment_on_pull`, `create_issue_comment`, `update_issue_comment`), each with its own marker and repeat rules. Missing markers cause job comments to misclassify as person comments, shared keys cause two jobs to overwrite each other, and direct calls bypass deduplication.

## What Changes
- Define one `CommentJob` enum and central marker registry (`src/devops_cli/roadmap/stores/comment_registry.py`), deriving `CONST_ROADMAP_JOB_COMMENT_MARKERS` and `COMMENT_JOBS` from it and covering `fix_checks`, `pr_conflicts`, `plan_drift`, `release`, `implement_run`, and `ai_review`.
- Add `RoadmapStore.job_comment(target, JobComment)` (`STATE` edits in place per job and key; `EVENT` deduplicates by sorted-facts SHA-256 stored in a trailing hidden key line, ignoring intervening person comments) and unified client-backed writer for issue and pull request targets without truncating body text.
- Key implement stop and stop-clear comments by `implement.job` so `implement: retry` is consumed once without looping.
- Update all comment readers (`HeldComment.by_person`, `trust.is_person_comment`, `comments_without_jobs`, `stage_rejected`, `retitle`, `repair`, `refine_resolve`, `resolve`) to classify strictly by leading marker header or registry key line, preventing marker-like prose from matching.
- Move all non-person-command comment callers in `src/devops_cli/` to the central writer and add AST invariants in `tests/invariants/test_architectural_invariants.py`.

## Capabilities
- `roadmap-job-comments`: Single `RoadmapStore.job_comment` writer, registry-derived marker enum, `STATE`/`EVENT` key semantics, reader classification, and AST invariants.

## Impact
- `src/devops_cli/roadmap/stores/comment_registry.py` (new)
- `src/devops_cli/roadmap/stores/comment_repeat.py`, `store.py`, `github_store.py`, `tests/support/fakes/roadmap_store.py`
- `src/devops_cli/roadmap/steps/comment.py` and all comment call sites/readers across `src/devops_cli/roadmap/`, `src/devops_cli/github/`, `src/devops_cli/ai/review/runner.py`
- `tests/invariants/test_architectural_invariants.py` and `tests/roadmap/stores/test_job_comment_writer.py`

## Feasibility
Verified against `origin/main`: all predecessor sub-issues of `#6193` (`#6194`–`#6199`, `#6215`) are closed. Dead modules `stage_ready.py` and `stage/plan_drift.py` were already removed in `#8280`. All active callers of `store.comment`, `create_issue_comment`, `update_issue_comment`, and `comment_on_pull` in `src/` remain and will move to the central writer.

## Existing Tool Considered
Alternatives check on #6200 returned `not-applicable` (internal refactor, no external tool). Estimated build cost: ~80k tokens, ~15k tokens/year maintenance, 5 working days.
