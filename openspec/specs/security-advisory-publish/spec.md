# security-advisory-publish Specification

## Purpose

Defines the automatic publication of due repository security advisories on release via `.github/workflows/release.yml` and the post-merge advisory preparation rule in `SECURITY.md`.

## Requirements

### Requirement: Automatic advisory publication on release
`.github/workflows/release.yml` SHALL call `advisories.yml` after `release` and `publish` succeed, and `SECURITY.md` SHALL document both the automatic publication rule (`patched_versions` at or below the released version) and the post-merge workstation preparation rule without stating that a person publishes advisories.

#### Scenario: Release workflow and policy validate
- **WHEN** `actionlint`, `zizmor`, and `SECURITY.md` checks run
- **THEN** both hooks exit 0, `release.yml` calls `advisories.yml` with `needs: [release, publish]`, and `SECURITY.md` holds the automatic publication and preparation rules
