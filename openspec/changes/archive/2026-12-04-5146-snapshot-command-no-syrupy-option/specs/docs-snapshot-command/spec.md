# docs-snapshot-command Specification

## Purpose
Document the supported syrupy snapshot update command and automatic amber file locking behavior under pytest-xdist in the testing guide.

## ADDED Requirements

### Requirement: Snapshot update command omits nonexistent lock flag
`docs/TESTING.md` SHALL document `uv run pytest <test-file> --snapshot-update` without `--snapshot-file-lock` or the obsolete `syrupy/issues/1237` lock claim, and SHALL state that syrupy locks the amber snapshot file by itself when pytest-xdist distributes work.

#### Scenario: Verifying the snapshot rule in docs/TESTING.md
- **WHEN** checks search `docs/TESTING.md` for snapshot instructions and run `uv run devops ci docs`
- **THEN** `uv run pytest <test-file> --snapshot-update` and automatic xdist locking are present, `snapshot-file-lock` and `syrupy/issues/1237` are absent, and docs validation passes
