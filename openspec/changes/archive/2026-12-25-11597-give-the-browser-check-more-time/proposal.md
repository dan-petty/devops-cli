# Proposal: #11597

## Why

GitHub cancels the check `Browser` on a slow runner, although the change has no fault (#11597). The job has a time limit of 2 minutes. In the last 24 completed runs before 2026-12-25 16:00 UTC, 21 runs of the job passed in 83 s on average and 107 s at most. One run was cancelled at the limit, because its checkout alone took 110 s. The row `watch` of the roadmap Service then stopped the item of that pull request (#11558).

## What Changes

- The job `browser` of `.github/workflows/ci.yml` gets a time limit of 5 minutes.

## Capabilities

- None. No spec states the time limit of a job, so `skip_specs` is `true`.

## Impact

Only a run of more than 2 minutes changes. A job that hangs now ends after 5 minutes. The usual run time does not change, so the average time of the check stays far below the 5 minutes of `AGENTS.md`.

## Existing Tool Considered

No tool applies: the change is one value of the workflow. The cost is about 10k tokens.
