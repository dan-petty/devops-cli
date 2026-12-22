# stage-branch-clone Specification

## Purpose

Publish `stage` commits directly from a real branch clone using `publish_branch` and unpinned `--force-with-lease`.

## Requirements

### Requirement: Real branch publish for stage
`stage_phases.push_plan` and `stage_job_phases._Publish.push` SHALL publish through `publish_branch` with bounded fetch, rebase onto `origin/<default>`, and unpinned `--force-with-lease`, and `_Publish.check` SHALL diff against `refs/remotes/origin/<default>`.

#### Scenario: Stage plan is published onto moved default branch
- **WHEN** `origin/<default>` advances during a stage job and `publish_branch` rebases the branch
- **THEN** `_Publish.check` inspects only the stage change's files against `refs/remotes/origin/<default>` and pushes with unpinned `--force-with-lease`
