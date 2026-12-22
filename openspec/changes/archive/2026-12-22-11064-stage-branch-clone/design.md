# Design

## Decisions
- Migrate `stage_phases.push_plan` to commit directly on the branch clone and call `publish_branch`.
- Migrate `stage_job_phases._Publish.push` to commit on a branch clone and call `publish_branch`, adding `default: str = ""` to `StageState` so `_Publish.check` diffs strictly against `refs/remotes/origin/<default>` after rebasing.
- Retain `plan.patch` size and `false_premise` validation in `_Publish.stage` so existing stage agent/publish safety tests remain intact.

## Rejected alternatives
- Diff against `self.state.base` in `_Publish.check` after rebasing: includes unrelated default-branch commits if `origin/<default>` advanced during the job.
