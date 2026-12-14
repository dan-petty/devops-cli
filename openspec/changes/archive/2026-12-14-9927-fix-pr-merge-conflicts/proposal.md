# Proposal: #9927

## Why

In #9927, the roadmap Service comments on conflicting person pull requests instead of fixing their merge conflicts. GitHub already shows the merge conflict status on each pull request, so the comment adds noise and leaves the conflict unresolved.

## What Changes

This change alters observable Service behavior and carries spec deltas for `roadmap-watch-row` and `roadmap-fix-conflict`. It fits one pull request.

- Remove merge conflict commenting (`DueStep.COMMENT_CONFLICT`, `Job.COMMENT_CONFLICT`, and the `watch` row conflict comment path).
- Route all conflicting open same-repo pull requests targeting the default branch from trusted authors (`OWNER`, `MEMBER`, `COLLABORATOR`) and bots to `fix-conflict` Jobs, regardless of `owner/*` labels, while skipping forks, untrusted authors, and stopped items.
- Keep ready person and claimed pull requests ready while dispatching `fix-conflict`; keep the draft cycle flow for unclaimed ready bot pull requests.
- Support non-roadmap same-repo pull requests (`FixConflictDue.item: int | None`) and persist their ended conflict unit outcomes in `watch.json`.
- Update `fix-conflict` admission and `prepare_round` (`authors=False`) so trusted same-repo branches with person commits rebase and push via the existing phased single-commit `--force-with-lease` path.

## Capabilities

### Modified Capabilities

- `roadmap-watch-row`: removes conflict commenting, routes trusted same-repo conflicts (including person, claimed, and non-roadmap pull requests) to `fix-conflict`, and persists non-roadmap conflict unit records in `watch.json`.
- `roadmap-fix-conflict`: admits open same-repo pull requests targeting the default branch from trusted authors and bots regardless of `owner/*` labels or person commits, and refuses forks, untrusted authors, non-default base branches, and stopped items.

## Impact

- Code: `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/due.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/roadmap/fix_checks_row.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/fix_conflict.py`, `src/devops_cli/roadmap/steps/fix_conflict_phases.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/help.py`.
- Manifests and docs: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/jobs.md`, `docs/CLUSTER.md`, and generated reference docs.
- Deleted internal code: `DueStep.COMMENT_CONFLICT`, `Job.COMMENT_CONFLICT`, `WatchLedgerEntry.commented_head`, `WatchRoundResult.commented_conflicts`, and the `COMMENT_CONFLICT` comment branch in `watch_row._apply_due_steps`.

## Feasibility

Confirmed in source before editing: `src/devops_cli/roadmap/steps/watch.py` (`_conflict_steps`) routed `not state.bot` to `DueStep.COMMENT_CONFLICT`, `src/devops_cli/roadmap/watch_row.py` (`_apply_due_steps`) posted `MESSAGES.roadmap.pr_conflicts_comment`, `src/devops_cli/roadmap/steps/fix_conflict.py` (`admission_bounds`) refused non-bot authors and `owner/*` labels, and `src/devops_cli/roadmap/steps/fix_conflict_phases.py` (`prepare_round`) passed `authors=confirm` to `clone_branch`. `k8s/devops/configmap.yaml` already sets `roadmap.fix_conflict.mode: "on"`.

## Existing Tool Considered

`devops roadmap step fix-conflict` already runs deterministic tier 1 rules (`uv lock`, generated docs, archive paths) and the shared model conflict resolver inside the three-phase zero-credential runner Job (ADR 0061). No external open tool covers this isolated three-phase workflow and `watch` row integration. Extending the existing step deletes the conflict-commenting path (`DueStep.COMMENT_CONFLICT`, `Job.COMMENT_CONFLICT`, `commented_conflicts`) with no new dependency.
