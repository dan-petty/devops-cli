# Design

## Decisions

- **Trust boundary (`SECURITY.md` item 14)**: `fix-conflict` admits only open same-repo pull requests (`not is_cross_repository`) targeting the default branch from trusted authors (`author_association in CONST_ROADMAP_TRUSTED_AUTHORS`) or bots. `PullStatus` reads `author_association`, `head.repo.full_name`, and `base.repo.full_name` in `src/devops_cli/github/client.py`, and `_OPEN_ROADMAP_PULLS_QUERY` reads `isCrossRepository` and `authorAssociation` in `src/devops_cli/roadmap/watch_row.py`.
- **No draft conversion for person or claimed PRs**: `watch.due_steps` never marks person PRs ready (`src/devops_cli/roadmap/steps/watch.py`), and `_delivery_held` in `src/devops_cli/roadmap/watch_row.py` holds ready marks for `owner/*`-claimed PRs. Routing person and claimed PRs directly to `DueStep.FIX_CONFLICT` keeps ready PRs ready instead of stranding them in draft.
- **Rebase and single-commit push**: `prepare_round` passes `authors=False` to `clone_branch` (`src/devops_cli/roadmap/steps/fix_conflict_phases.py`), and `publish_round` reuses `publish_patch` (`--force-with-lease`, one commit of the bot) so ADR 0061 agent token isolation stays intact.
- **Non-roadmap pull request tracking**: `FixConflictDue.item` and `RunnerUnit.item` become `int | None`, because `build_job` (`src/devops_cli/k8s/cluster_job.py`) and `RepoRef.unit_name` (`src/devops_cli/github/repo_ref.py`) already accept `item=None`. Ended non-roadmap conflict units persist in `WatchLedgerEntry.conflict_units` in `watch.json` so expired 24-hour Kubernetes Jobs do not relaunch on the same `<pull>:<base>:<head>`.
- **Historical comment recognition**: `CommentJob.PR_CONFLICTS` stays in `src/devops_cli/roadmap/stores/comment_registry.py` so `is_registered_job_comment` still recognizes older conflict comments on GitHub.

## Rejected alternatives

- **Keep conflict commenting for person pull requests**: Rejected by the owner in #9927 because GitHub already displays merge conflicts on pull requests (`src/devops_cli/roadmap/steps/watch.py` `_conflict_steps`).
- **Create a merge commit instead of rebasing with `--force-with-lease`**: Rejected in favor of reusing the existing single-patch `publish_patch` boundary (`src/devops_cli/roadmap/phases/publish.py`), which preserves ADR 0061 zero-credential agent isolation with no second publish path.
- **Skip `owner/*`-claimed pull requests**: Rejected by the owner so locally opened agent and human pull requests (which carry `owner/agent` or `owner/human` via `devops repos worktrees add`) still receive automated conflict fixes while only stopped items (`ImplementRecordKey.STOPPED`) halt.
