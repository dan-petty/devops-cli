# Proposal: #10857

## Why
The Renovate group `devops-cli` of dan-petty/homelab fails `make k8s-parity` (`parity.pins`) after many releases, and the group pull request stays red until the next Renovate run, 2 hours later. Renovate reads the published release and the GHCR tag of each image on its own. The `Publish` workflow moved them some minutes apart: in run 50700038886 the release was public at 00:21:09Z, and the image tags moved at 00:23:56Z, 00:24:29Z and 00:27:15Z. Before #10832 the release came last, and the gap was in the other direction (#10857).

## What Changes
- The `Attest` job of each image (before, `Attest & Tag`) attests the digest and uploads the artifact `release-image-<image>`, which names the digest and its tags. It moves no tag.
- `Upload Release Assets` attaches the files and leaves the release a draft (`publish: false`).
- A new job `Tag the Images and Publish the Release` waits for the image jobs, puts the release tag and `latest` on each image that uploaded an artifact, and then publishes the release. It reads no result of the image jobs, so a failed image job still leaves no draft (#10831).
- `review-link` needs the new job, because it reads `publishedAt`.

## Capabilities
- `release-publication`: one job moves the image tags and publishes the release.
- `release-images`: the image jobs attest and move no tag.
- `mcp-server-image`, `roadmap-implement-runner`: the job names of the release.

## Impact
A release stays a draft some minutes longer, until the image jobs end. The gap between the image tags and the release becomes a few seconds.

## Feasibility
The jobs of run 50700038886 and the failed runs of homelab `renovate/devops-cli` on 2026-12-19 16:25, 2026-12-20 10:22 and 2026-12-21 00:22 show the split. `minimumReleaseAge` in homelab cannot close the gap: the Renovate docker datasource gives release timestamps only for Docker Hub (`releaseTimestampNote` in `lib/modules/datasource/docker/index.ts`), not for GHCR. `actions/download-artifact` v8.0.2 downloads nothing and passes when its `pattern` matches no artifact (`src/download-artifact.ts`), so the release is published also when each image job failed.

## Existing Tool Considered
The Docker pattern for builds on many runners: each job uploads its digest as an artifact, and one merge job moves the tags ("Distribute build across multiple runners", docs.docker.com). `actions/upload-artifact`, `actions/download-artifact`, `docker buildx imagetools create` and `gh release edit`, which the workflows already use. No new tool. The change deletes the step `Tag the Attested Image` of `release-image.yml`.
