# Proposal: Publish a repository security advisory when the release with its fix ships (#5308)

## Why

The release workflow template (v0.19.1) already renders `.github/workflows/release.yml` with the `advisories` job calling `advisories.yml` after `release` and `publish`. `SECURITY.md` still documented manual disclosure after deployment instead of automatic publication and the post-merge advisory preparation rule.

## What Changes

- Replace the manual Public Disclosure line in `SECURITY.md` with the automatic release-workflow publication rule and the four-step workstation preparation rule run after the public fix merges to `main`.
- Verify `.github/workflows/release.yml` calls `advisories.yml` after `release` and `publish` and passes `actionlint` and `zizmor`.
