# Design

## Decisions

- `uv-seed` is one more matrix value. The job builds the image reference and the SARIF category from the name, so no other line of the job changes.
- `devcontainer-image.yml` keeps its `paths` filter and gets `.node-version`, which the build action and the smoke action read.
- The filter does not get `.trivyignore.yaml`. Owner decision O2 (#4658) is that the image builds only on its own inputs and on the schedule. The ignore file is no input of the build, and the scan of this job only reports.
- `pull_request` tests a change of the setup steps before the merge, and `push` tests it on `main` after the merge. A release tag matches no `branches` filter, so it starts no run.
- The concurrency group is `${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: true`, the form of `image-rescan.yml`. It is a setting of the workflow and not of the job.

## Rejected alternatives

- Keep `push` on each branch and put the two events in one concurrency group of the branch name. One of the two runs of a commit then ends as cancelled on that commit. Runs 46482898847 and 46482917767 are such a pair of one commit.
- Remove `push`. A merge to `main` then starts no run of the merged steps, and the agent runs them from the default branch only, as the header of `copilot-setup-steps.yml` says.
- Remove the `paths` filter of `devcontainer-image.yml`. Each pull request then starts a build of more than 5 minutes. `docs/SDLC.md`, "Where a Check Runs", scopes a check that is not required to its paths.
- Add `.trivyignore.yaml` to the filter. The image jobs of `ci.yml` already scan with the file on each pull request that changes it, and the scan of the `Service Image` job fails a finding. For 24 commits of `main` from 2026-11-01 to 2026-11-30, the path adds an image build of more than 5 minutes, and 22 of the 24 changed no entry that an image scan reads.
