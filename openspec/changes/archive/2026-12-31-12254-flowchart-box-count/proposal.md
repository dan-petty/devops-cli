# Proposal: #12254

## Why

The hook `pygrep-mermaid-box-count` refuses a flowchart that agrees with rule D4 of `docs/DESIGN.md`. It counts the title of a group as a 16th box when the group stands after 15 boxes. It also counts a text such as `run(cmd)` in a box name or in the label of a line as a box. No published document has one of these forms today, so the fault appears only for the next author.

## What Changes

- The pattern of the hook skips the line of a group, a text in quotes and a label between two `|`, and it cannot go back into them.
- The comment of the hooks and the requirement state what the hooks do not read.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: what the count of the boxes leaves out, and the place of the fence.

## Impact

- Changed: one entry and two comments of `.pre-commit-config.yaml`.
- The limits stay: 28 characters, 15 boxes and 6 groups.
- No new dependency, setting, token or network access.
