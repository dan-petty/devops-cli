# Proposal: Add devops roadmap eval review and human verdict labels

## Problem

Issue #10751 notes that the `review` job logs `model`, `route`, and `input_tokens_max`, but no command compares its verdict with a person's verdict on closed pull requests.

## Change

- Add `human-verdict/mergeable`, `human-verdict/reject`, and `human-verdict/issue-changed` to `WORKFLOW_LABELS` in `src/devops_cli/roadmap/workflow_labels.py`. Do not duplicate them in `.github/labels.yml`.
- Add read-only `GitHubClient.list_closed_pulls(repo)` in `src/devops_cli/github/client.py`.
- Add `devops roadmap eval review` in `src/devops_cli/commands/roadmap_eval_review.py` and register it in `src/devops_cli/commands/roadmap_eval.py`.
- Add help text in `src/devops_cli/lang/en/help.py` and regenerate `docs/commands/roadmap.md`.
- Document `devops roadmap eval review`, `p90` `input_tokens_max` of `--by-model`, and that `judged` alone does not suffice in `docs/roadmap/job-success.md`.
- Add unit tests in `tests/commands/test_roadmap_eval_review.py`.
