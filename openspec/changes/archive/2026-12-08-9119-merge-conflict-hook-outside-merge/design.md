# Design

## Decisions
- Use the option of the hook that exists. The hook reads only the lines that start with a marker, so markdown that quotes a marker in a sentence or a code span does not match.
- Delete each marker line only. In each file the text on both sides of the marker is whole and is not repeated.

## Rejected alternatives
- A new ast-grep or regex hook: it duplicates `check-merge-conflict`.
