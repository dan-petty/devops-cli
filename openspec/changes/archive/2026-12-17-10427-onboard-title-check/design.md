# Design

## Decisions
- Row 9 uses the rule of row 10 (#10416), now one function for both.
- ruamel.yaml edits the render, so the comments of the template stay. A render with no removed
  check is written byte for byte.

## Rejected alternatives
- An optional title check in the template of dan-petty/infra. The template cannot know which
  workflow a repository removed.
