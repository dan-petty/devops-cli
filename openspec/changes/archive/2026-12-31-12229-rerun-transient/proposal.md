# Proposal: #12229

## Why
A check of a pull request can fail for a cause outside the change, and someone then starts the job again (#12229). In the logs of 2026-12-16 to 2026-12-30, 11 of the 225 failed first attempts of this repository had only temporary causes.

## What Changes
- `.github/workflows/rerun-transient.yml` calls the reusable workflow `rerun-transient.yml` of dan-petty/github-workflows for `CI Quality Gate`, `PR Checks`, `Private-data guard` and the six workflows with a path or event filter.
- That workflow runs the failed jobs again, one time, when the log of each failed job shows a temporary cause. It leaves a failed test as it is, it writes one comment on the pull request, and it changes no code.

The change adds a CI workflow and alters no behavior that a consumer observes, so it has no spec delta. It fits one pull request.

## Capabilities
None: no spec changes.

## Impact
The new workflow and `docs/SDLC.md`. `Preview Image` stays out, because it pushes an image. The Service can also push an empty commit to one of its own pull requests after a cancelled check or a failure of class `ci_infra` (#11599, #11652). The new job reruns only the current head, so the two never act on one commit after that push.

## Feasibility
- The counts come from the released script: `rerun-transient.sh --classify` of github-workflows v0.30.0 on the saved log of each failed job.
- GitHub starts a `workflow_run` workflow from the default branch only, so its first live run comes after the merge.

## Existing Tool Considered
The reusable workflow of dan-petty/github-workflows, which this change uses. GitHub has no setting that runs a failed job again by itself.
