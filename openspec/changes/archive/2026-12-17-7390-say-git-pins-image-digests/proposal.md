# Proposal: #7390

## Why
Comments, docstrings and test texts say that Argo CD Image Updater writes the digests of the
devops-cli images. It does not: git pins the release tag and the digest of the 3 images, and
Renovate moves them (dan-petty/homelab#943).

## What Changes
The texts outside the documents say what pins the images. Pull request #10447 corrects the
documents.

## Capabilities
None. The behavior of no command changes.

## Impact
Comments, docstrings and test texts only.

## Feasibility
dan-petty/homelab#943 closed on 2026-12-16, and Application `devops` pins the tag and the digest
of each image in `spec.source.kustomize.images`.

## Existing Tool Considered
Renovate pins the images already. It does not correct prose.
