# Proposal: #11419

## Why

Two workflows check the images of a pull request (#11419). `.github/workflows/image.yml` builds and scans three images. `.github/workflows/image-scan-pr.yml` scans the published devcontainer image. The second file repeats the trigger with its 19 paths, the concurrency rule and the condition for a release pull request. The pre-push hook `image-scan-paths` exists only to compare the two lists of paths.

The scan got a workflow of its own because the image jobs were in `ci.yml`, which has no filter for paths (#7654). The image jobs moved to `image.yml` with such a filter (#7330). One file can now hold the three jobs.

## What Changes

- The job `devcontainer-image-scan` moves to `image.yml` and does not change. `image-scan-pr.yml` goes.
- The hook `image-scan-paths` goes, because one list is left.
- `docs/SDLC.md` describes the three jobs of the workflow `Image`.
- Two living specs give rules for `image-scan-pr.yml`, so the change carries a delta for each of them. `roadmap-failure-taxonomy` names the file only in the text of an old error message, so it does not change.

## Capabilities

- Modified: `ci-devcontainer-image` (the workflow that holds the scan, and no scenario for the hook).
- Modified: `ci-image-scan` (the job that scans the published DevContainer image).

## Impact

- The check runs keep their names: `Service Image / Image`, `Runner Image / Image` and `DevContainer Image Scan`. Only the workflow name beside the scan changes, from `Image Scan (Pull Request)` to `Image`. The ruleset of `main` requires none of these checks.
- The scan starts for the same pull requests as before, also for a draft and for a fork, with the same permissions. It still only reports. A CRITICAL finding still fails the job of the Service image and the job of the MCP server image.
- A pull request that changes only the scan job now starts it. The old file was not in its own list of paths.
- A manual run of `Image` also builds three images. `Image Rescan` scans only published images, and a person can start it too.
- The time limits of the pre-push hooks add up to 116 seconds and no longer to 119, with the reserve of 25 seconds. The limit is 120 seconds.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- The two old files, read as YAML, have equal triggers, permissions and concurrency rules. The scan job and the two image jobs are equal before and after the move.
- On 2026-12-24, the newest 100 runs of each workflow had the same 100 head commits. Both workflows skipped the 31 heads of a release pull request. GitHub listed no manual run of either workflow.
- Code scanning compares the categories and not the workflow files. `main` gets its four Trivy categories from `release.yml` and `image-rescan.yml`, and a pull request got them from `image.yml` and `image-scan-pr.yml`. The check `Trivy` ended `success` on 64 of the newest 65 heads with a successful `Image` run. The other pull request merged 20 seconds after its last image job.
- `actionlint` and `zizmor` report no finding.
- Not checked: a run on GitHub. A pull request that changes `image.yml` starts the three jobs, so the pull request of this change shows them.

## Existing Tool Considered

The filter `on.pull_request.paths` of GitHub Actions covers the need. The change adds no tool and no code. It deletes a workflow of 74 lines and a hook of 15 lines.
