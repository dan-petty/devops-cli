# Design

## Decisions

- **Add an `event` field to the check, with the default `push`, and read the job `DevContainer Image` with the event `pull_request` and no branch.**: The workflow has no `push` trigger, and the 10 runs of the issue are pull request runs.
- **Keep the limit of 360 s and the check, and defer the cut of the build time to #7984.**: The issue forbids a higher limit and the removal of the check, and no record names the layers that miss the cache.
- **Count the conclusion of the job, as the base requirement says, and use the existing label `priority/p0-critical` for the issue.**: One rule for each job keeps the check simple, and the alarm labels of the code already hold that label.
- **Name the scope of a check with no branch as its event in the report, the alarm title and the alarm marker.**: An empty branch would print as a blank, and the marker must tell this check from the others.

## Rejected alternatives

- **Read the push runs of the workflow.**: `.github/workflows/devcontainer-image.yml` lists only `pull_request`, `schedule` and `workflow_dispatch` under `on:`, so a read of push runs is always short.
- **Raise the limit to 480 s or remove the check.**: AGENTS.md rule 5: `Never lower a threshold unless the owner allows it` and a check over 5 min + 1 min tolerance is a P0 bug; the issue says `Do not raise the limit and do not remove the check`.
- **Cut the build time in this pull request.**: #7984 holds that part, and `src/devops_cli/ci/job_time.py:class JobTimeCheck` holds no record of the layers that miss the cache: it holds only workflow, branch, job, runs and limit.
- **Adopt github_actions_exporter.**: The alternatives block of the issue says it lacks `No roadmap issue with priority P0` and `Needs a webhook endpoint and a Prometheus stack`.
