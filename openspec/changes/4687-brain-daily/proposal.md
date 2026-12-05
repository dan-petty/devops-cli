# Proposal: #4687

## Why
No scheduled job keeps the project brain index clean, prunes stale keys, checks dead references, applies deterministic consolidations, or evaluates entry quality daily.

## What Changes
- Add the `devops roadmap brain` command group with `daily`, `repair`, `consolidate`, and `evaluate` subcommands (`--dry-run`, `--confirm`, `--repo`, `--format`).
- Add `RoadmapBrainConfig` (`mode` starting at `plan` and hard `daily_cap_usd` ceiling of `0.10` USD) and bounded task defaults.
- Add `repair` (off-repo removal before 1,000-key deletion limit, block rebuild via temp key + `RENAME`, link checks up to 100 per run marking `dead` on two 404s, TTL repair on `valkey-devops`, block corrections up to 10 via read-before-write, tracker issue creation, undurable insight gauge, no due marks).
- Add `consolidate` (rule merges by canonical `tool_id`, `(repo, path)`, and Jaccard >= 0.5; bounded 200 changes, 10 unjudged shortlists, 20 Jev `brain.merge_same_need` calls in `shadow` mode, hard USD cap).
- Add `evaluate` (deterministic freshness/source/use/support scoring up to 300 entries marking `stale`/`weak`, up to 50 Jev `brain.entry_quality` calls in `shadow` mode, 0 generative calls).
- Skip issues carrying `type/epic` and the brain tracker marker across `intake`, `refine`, `alternatives`, and `stage` selections.
- Emit audit logs (`devops_cli.roadmap.brain`, ids only), `brain-events` `XADD` entries, and the five `devops_cli_brain_*` instruments, with safe stop on SIGTERM (`result=stopped`, exit `0`) and exit `75` on Valkey connection failure.
- Add Argo `WorkflowTemplate` `roadmap-brain` and `CronWorkflow` `brain-daily` in `k8s/devops/`.

## Capabilities
- `project-brain/upkeep`: Daily automated upkeep (`daily`, `repair`, `consolidate`, `evaluate`) for the project brain.

## Impact
- `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/commands/roadmap.py`
- `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `brain_merge.py`, `brain_quality.py`
- `src/devops_cli/roadmap/stores/store.py`, `intake/intake.py`, `alternatives.py`
- `k8s/devops/workflowtemplate-roadmap-brain.yaml`, `cronworkflow-brain-daily.yaml`, `kustomization.yaml`

## Feasibility
Verified against existing `BrainIndex`, `ValkeyCacheTier.watch_and_write`, `DecisionPoint`, `WorkflowTemplate`/`CronWorkflow` manifests, and unit/k8s/OpenSpec validation suites.

## Existing Tool Considered
Argo Workflows (`in-use` per alternatives check) provides cron scheduling, `Forbid` concurrency, `brain` mutex synchronization, and exit `75` retry strategy.
