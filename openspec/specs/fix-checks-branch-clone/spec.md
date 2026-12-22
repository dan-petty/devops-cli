# fix-checks-branch-clone Specification

## Purpose

Publish `fix_checks` commits directly from the real branch clone using `publish_branch` and unpinned `--force-with-lease`.

## Requirements

### Requirement: Real branch publish for fix_checks
`fix_checks` SHALL leave repaired commits on the branch clone without writing a patch file, and `job_repair` SHALL publish through `publish_branch` using the default branch from GitHub status and mapping `HeadMovedError` to `FailureClass.HEAD_MOVED`.

#### Scenario: Head moves after fetch and rebase
- **WHEN** `publish_branch` raises `HeadMovedError` during `fix_checks` publish
- **THEN** `_push` returns `FixChecksResult.SKIPPED` with `failure=FailureClass.HEAD_MOVED`
