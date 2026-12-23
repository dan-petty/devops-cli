# Proposal: #11144

## Why
The step `Check Release Pull Request Files` fails on some GitHub-hosted runners (#11144). The HTTP client of devops-cli refuses the address of `api.github.com` there with `SSRFBlockedError`. The release pull request then waits until someone runs the job again.

## What Changes
- The step of `Tests on Main` reads the files of the compare with `gh api` and writes them to a JSON file.
- `python -m devops_cli.release.release_files` takes that file with `--files` and sends no request. The option `--repo` goes away.
- The job loses the permission `pull-requests: read`, because no step reads the pull request.

## Capabilities
- Modified: `release-scheduled-merge`.

## Impact
The check gives the same result for the same files. A failed read fails the step, as before. The egress rules of devops-cli do not change. The change fits one pull request.

## Feasibility
- The next step of the same job uses `gh` with the same token, so `gh` needs no install.
- On 2026-12-23, a compare of 550 commits gave 300 files on page 1 and no file list on page 2. The commit pages do not hold more files.
- The compare of release pull request 11142 gave the four release files, each with the status `modified`.

## Existing Tool Considered
`gh` is on the hosted runner image. `pr-checks.yml` uses the same pattern for `release_title`.
