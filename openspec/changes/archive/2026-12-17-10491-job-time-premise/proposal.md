# Proposal: #10491

## Why

The stage job read "`NodeRebooted` stays true while node uptime is under 1800 seconds", a sentence about an alert rule, as a limit of a CI job. It asked the repository of the item for the runs of `ci.yml`. homelab has no `ci.yml`, so GitHub answered 404, the item failed as `ci_infra` 4 times, and `RoadmapJobInfraShare` fired (#10460).

## What Changes

- The stage job reads a CI job-time limit only from a sentence that holds the word "job" between the code span of the check and "under N s".

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/premise`: a limit that states no job is not a CI job-time limit.

## Impact

- `src/devops_cli/roadmap/stage/stage_time.py`, the pattern `_JOB_TIME_LIMIT`.
- `tests/roadmap/stage/test_roadmap_stage_time.py`.
- `docs/ROADMAP_WORKFLOW.md`, the sentence of the premise check.
- An item that states a job limit with no word "job" after the code span gets no check now, such as "`Tests & Coverage` stays under 300 s" or "the job `Tests & Coverage` stays under 300 s".

## Feasibility

The log of the stage Job of dan-petty/homelab#1681 on 2026-12-17 10:09 UTC names `GET /repos/dan-petty/homelab/actions/workflows/ci.yml/runs` and HTTP 404. The edit history of that issue holds the sentence, and `job_time_premise` of `main` returns `NodeRebooted` and 1800 for it. The new test fails on `main` for 3 such sentences.

## Existing Tool Considered

The change narrows one regular expression of the standard library. No tool covers this rule.
