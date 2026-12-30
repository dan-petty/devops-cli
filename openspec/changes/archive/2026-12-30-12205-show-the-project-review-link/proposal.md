# Proposal: #12205

## Why

The project review link of a GitHub release shows as raw text. The line starts with an HTML comment, and Markdown reads such a line as raw HTML, so it shows no link.

## What Changes

- The line of the project review starts with the link and ends with the marker.

## Capabilities

### Modified Capabilities

- `release-publication`: the marker of the project review line is at its end.

## Impact

`src/devops_cli/roadmap/release_review.py` and its tests. The change fits one pull request. Releases that are already published keep the raw text.

## Feasibility

- The notes of release `v0.456.2` hold the line `<!-- devops-project-review --> [Project review for 2026-W53](...)`.
- CommonMark starts an HTML block at a line that begins with `<!--`. The block ends at the line that holds `-->`, so the link on that line is not read as Markdown.
- `update_release_body` finds the line by the marker at any position, so it also replaces a line in the old form.

**Premise verdict:** holds

## Existing Tool Considered

The change moves the marker in a function that the repository has. It adds no tool.
