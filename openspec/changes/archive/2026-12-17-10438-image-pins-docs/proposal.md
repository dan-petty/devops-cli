# Proposal: #10438

## Why
`docs/CLUSTER.md` says that Argo CD Image Updater keeps Application `devops` on the digests of the `latest` images and commits nothing to git. dan-petty/homelab now pins each image with a release tag and a digest in git, and Renovate moves them.

## What Changes
- Section "Service Image Updates" of `docs/CLUSTER.md` describes the pins in git and the Renovate group.
- Rule SC5 of `docs/SERVICE_PATTERNS.md` names who pins each project image.

## Capabilities
None. This change corrects documents.

## Impact
No behavior changes.

## Feasibility
On 2026-12-17, `k8s/argocd/apps/devops.yaml` of dan-petty/homelab held a tag and a digest for each image, and `kubectl -n argocd get imageupdater` showed only `service-repos`.

## Existing Tool Considered
Not applicable: a document correction.
