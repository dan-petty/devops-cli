# Proposal: #11399

## Why

In mode `on`, the issue that `devops roadmap step grade-check` keeps for a workflow has no end (#11399). A grade-100 issue closes only when `stable_100_days` is 7 or more, and the command never sets this parameter. After an agent does the measure check and closes the issue, the next run files it again, because the step reads open issues only. An open issue whose held grade becomes `too few` stays open, because no close rule reads that grade.

## What Changes

- A closed grade-100 issue stops a new one until the workflow leaves grade `100`.
- An open grade issue closes with one comment when its held grade becomes `too few`.
- The parameter `stable_100_days` and its close rule go away.

The change fits one pull request, together with #11401 in the same step.

## Capabilities

### Modified Capabilities

- `roadmap-grade-check`: the end of each grade issue.

## Impact

- Source: `src/devops_cli/roadmap/steps/grade_check.py`.
- Document: `docs/roadmap/job-success.md`.
- The mode of the step stays `plan`. #8866 sets it to `on`.

## Feasibility

**Premise verdict:** holds, read on 2026-12-25 from the cluster with version 0.424.8.

- The 22 runs of 9 days plan the same grade-100 create for dan-petty/devops-cli, and the 22 runs plan it for dan-petty/homelab.
- With the live daily checks of both repositories, the change plans 0 grade-100 creates when the issue closed 0, 1.5, 5, 13 or 30 days before, and 1 create for each repository with no issue.

## Existing Tool Considered

The issue search that the step sends returns closed issues with their close time, so the change adds no request and no dependency. Internal code deleted: the `stable_100_days` parameter and its rule.
