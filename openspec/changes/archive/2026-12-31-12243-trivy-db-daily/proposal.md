# Proposal: #12243

## Why
Each image scan of a pull request downloads the Trivy databases (#12243). From 2026-12-24 to 2026-12-30, the 643 runs of `image.yml` downloaded the vulnerability database (150 MiB) 1,828 times and the Java database (976 MiB) 1,185 times. The databases change a few times a day at most, and a registry that does not answer fails the scan.

## What Changes
- `.github/workflows/trivy-db.yml` calls the reusable workflow `trivy-db.yml` of dan-petty/github-workflows two times a day. It keeps one copy of the two databases in the Actions cache of `main`.
- `image.yml` calls the release of `image.yml` that reads the copies. The Runner Image job sets `java-db`.
- The action `image-scan` takes the input `database-dir`. Only the job `DevContainer Image Scan` sets it.
- The scans of a release, the manual build and the weekly rescan download their own databases, as before.

It fits one pull request.

## Capabilities

### Modified Capabilities
- `ci-image-scan`: the scans of a pull request read the copies of the databases.

## Impact
The two workflows, the action and `docs/SDLC.md`. The copies need about 2.1 GB of the Actions cache.

## Feasibility
- Read with Trivy 0.77.0 on 2026-12-31: Trivy makes no request for a valid copy, downloads a new database for an old copy, and exits 1 when the copy is old and no registry answers.
- GitHub gives the caches of `main` to each pull request.

## Existing Tool Considered
`actions/cache` and Trivy, which this change uses through the reusable workflows of dan-petty/github-workflows.
