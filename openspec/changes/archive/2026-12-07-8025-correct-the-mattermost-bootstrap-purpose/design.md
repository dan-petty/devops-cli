# Design

## Decisions

### Edit the Purpose by hand and say so

The grounding check accepts an edit of a living spec in a pull request that adds the archived folder of the issue that it closes, so this pull request edits the Purpose and archives its own change.

## Rejected alternatives

- A delta Purpose. Rejected: OpenSpec ignores it for a spec that exists.
- A check that compares a Purpose with its requirements. Rejected by the owner decision of 2026-12-01.
