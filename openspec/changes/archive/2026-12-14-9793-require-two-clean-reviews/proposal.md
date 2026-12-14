# Change: Require two distinct clean reviews on the head SHA in `resolve_review_decision` (#9793)

## Why
`resolve_review_decision` previously returned `APPROVED` on a single approval and accepted reviews without checking `commit_id` when `head_sha` was empty. Requiring at least two distinct reviewers on the exact head commit ensures one clean review cannot pass the review gate and an unread head fails closed.

## What Changes
- Define `CONST_PR_REQUIRED_CLEAN_REVIEWS: Final[int] = 2` in `src/devops_cli/config/constants.py`.
- Update `resolve_review_decision` in `src/devops_cli/github/pr_monitor.py` to count distinct reviewers whose latest review state is `APPROVED` on `head_sha`, require at least `CONST_PR_REQUIRED_CLEAN_REVIEWS` (2), and fail closed to `REVIEW_REQUIRED` when `head_sha` is empty.
- Update and add tests in `tests/github/test_github_pr_monitor.py` and `tests/commands/test_pr.py`.

## Impact
- Affected specs: `pr-monitor`
- Affected code: `src/devops_cli/config/constants.py`, `src/devops_cli/github/pr_monitor.py`
- Affected tests: `tests/github/test_github_pr_monitor.py`, `tests/commands/test_pr.py`
