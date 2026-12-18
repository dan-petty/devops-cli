# Proposal: #10496

## Why

The job-time check of the `stage` job asks each repository for the runs of `ci.yml`. A repository
with no `ci.yml` answers 404, so an item with a job-time limit failed as `ci_infra` on each retry.

## What Changes

The stage job treats the 404 as a limit that it cannot check, logs it and stages the item.

## Capabilities

`roadmap-stage/premise`: one added requirement.

## Impact

Items of a repository with no `ci.yml` are staged.

## Feasibility

The new test ended `ci_infra` before the change. dan-petty/homelab holds no `.github/workflows/ci.yml`.

## Existing Tool Considered

None applies: the change is in the check of this project.
