# Proposal: #10579

## Why
An owner comment can say "close after time X". The text is free, so the Service cannot act on it.

## What Changes
- A marker `<!-- devops-close-after YYYY-MM-DDTHH:MMZ -->` in a comment of a person with write access sets a not-before time for the close of a quiet alert issue.
- `devops roadmap close-after <issue> <timestamp>` posts the marker.
- The blocked status text names the marker and the command.

## Capabilities
- `close-after-marker` (new).

## Impact
The incident close of #10577 and one new command.

## Feasibility
`IssueComment` gets `author_association`, which GitHub returns.

## Existing Tool Considered
None found (alternatives check of 2026-12-18).
