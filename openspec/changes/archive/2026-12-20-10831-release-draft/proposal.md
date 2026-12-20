# Proposal: #10831

## Why
A release stays a draft until every image job passes (#7444). One failed image job leaves a draft that nothing removes, so the releases page collects old drafts and their versions have no release.

## What Changes
- `Upload Release Assets` needs only the guard job. It attaches the files and publishes the release.
- A failed image job fails that job alone.
- The guard deletes no draft release, and its token only reads.
- The row `release_comments` treats a release with no image as not live, at any age.

## Capabilities
- `release-publication`: the publication no longer waits for the images.

## Impact
A release can be public some minutes before its images. dan-petty/homelab moves its git pins and image pins in one Renovate group, and `make k8s-parity` fails until both name one release.

## Feasibility
15 version tags have no release. Their runs failed or were cancelled in an image job: a missing file in the DevContainer build, a connection reset, a registry 403, a transparency log 5xx, scan findings, a scan timeout.

## Existing Tool Considered
GitHub immutable releases (draft, upload, publish) and release-please `draft`, as they ship. No new tool.
