# Design

## Decisions

- `uv-seed` is one more matrix value. The job builds the image reference and the SARIF category from the name, so no other line of the job changes.
- `devcontainer-image.yml` keeps its `paths` filter and gets only the two files that its actions read.
- `pull_request` tests a change of the setup steps before the merge, and `push` tests it on `main` after the merge. A release tag matches no `branches` filter, so it starts no run.
- The concurrency group is `${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: true`, the form of `image-rescan.yml`. It is a setting of the workflow and not of the job.

## Rejected alternatives

- Keep `push` on each branch and put the two events in one concurrency group of the branch name. One of the two runs of a commit then ends as cancelled on that commit. Runs 46482898847 and 46482917767 are such a pair of one commit.
- Remove `push`. A merge to `main` then starts no run of the merged steps, and the agent runs them from the default branch only, as the header of `copilot-setup-steps.yml` says.
- Remove the `paths` filter of `devcontainer-image.yml`. Each pull request then starts a build of 6 to 12 minutes. `docs/SDLC.md`, "Where a Check Runs", scopes a check that is not required to its paths.
- Leave `.trivyignore.yaml` out of the filter because the pull request scan only reports. An ignore file that is not valid ends the scan with exit code 1, and without the path 24 of the 27 changes from 2026-11-01 meet that scan first on `main`.
