# Proposal: #7950

## Why

Release `v0.265.0` stayed a draft because one `docker pull` of the job `Runner Image / Verify` ended with `connection reset by peer`, and nothing ran the pull again (run 46511746985).

## What Changes

- The step `Pull the Image by Digest` of `.github/workflows/release-image.yml` tries the pull at most 3 times, with 15 and 30 seconds between the tries. The job fails after the third try.

## Capabilities

- Modified: `release-images`.

## Impact

- A short registry error no longer stops a release. A pull that fails 3 times stops it as before, 45 seconds later at the most plus the time of the pulls.

## Feasibility

The run script of the step, with a `docker` that fails a set number of times: no failure gives 1 pull and exit 0, 2 failures give 3 pulls and exit 0, and 3 failures give 3 pulls and exit 1.

## Existing Tool Considered

`docker pull` of the GitHub runner has no retry option; the option `--retry` is of Podman. A retry action adds a third-party dependency for a loop of a few lines. The loop costs about 1,000 tokens and 5 minutes.
