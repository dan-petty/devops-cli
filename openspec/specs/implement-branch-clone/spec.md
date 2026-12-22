# implement-branch-clone Specification

## Purpose

Publish `implement` commits directly from the real branch clone using `publish_branch` and unpinned `--force-with-lease`.

## Requirements

### Requirement: Real branch publish for implement
`implement` SHALL leave commits on the real branch clone without writing a patch file, and `_push` SHALL publish through `publish_branch` with bounded fetch, rebase onto `origin/<default>`, and unpinned `--force-with-lease`.

#### Scenario: Publish runs on the real branch clone
- **WHEN** `implement_phases._push` publishes a completed agent run
- **THEN** it calls `publish_branch` with `folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME` and `default_branch=state.default`
