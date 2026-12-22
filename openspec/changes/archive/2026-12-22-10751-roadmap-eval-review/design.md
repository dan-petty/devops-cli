# Design: devops roadmap eval review

- Shared `human-verdict/*` labels live only in `WORKFLOW_LABELS` (`src/devops_cli/roadmap/workflow_labels.py`).
- `evaluate_review_pulls(repo, client=..., judge=...)` filters closed PRs labeled `human-verdict/mergeable` or `human-verdict/reject`, skips `human-verdict/issue-changed` and unlabeled PRs, builds a `ReviewCase` from each PR and its linked issue (`Closes #N`), calls `judge.judge(case)`, maps binary person verdicts to `ReplyVerdict`, and prints `agreement=<ratio:.2f> count=<n>`.
- The command writes nothing to GitHub.
