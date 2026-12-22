# fix-conflict-branch-clone Specification

## Purpose

Publish `fix_conflict` commits directly from the real branch clone using bounded fetch, rebase, and unpinned `--force-with-lease`.

## Requirements

### Requirement: Real branch publish for fix_conflict
`fix_conflict` SHALL leave resolved commits on the branch clone without writing a patch file, and `publish_branch` SHALL fetch those commits as pure git objects, run one bounded `git fetch origin` and `git rebase origin/<default>`, enforce existing tree safety refusals, and push with unpinned `--force-with-lease`.

#### Scenario: Default branch moves during the job
- **WHEN** `origin/<default>` advances before `publish_branch` runs
- **THEN** `publish_branch` rebases onto the new default tip and pushes with `--force-with-lease`

#### Scenario: Remote branch moves after bounded fetch and rebase
- **WHEN** `origin/<branch>` advances between the bounded fetch and push
- **THEN** `publish_branch` raises `HeadMovedError` and `fix_conflict_phases` reports `FailureClass.HEAD_MOVED`
