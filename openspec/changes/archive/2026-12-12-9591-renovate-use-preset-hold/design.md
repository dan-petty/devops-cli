# Design

## Decisions
- The preset owns the rule: each repository that extends it gets the same behavior, and one place changes it.

## Rejected alternatives
- Keep the copy as a safeguard. A second copy drifts from the preset and hides a change of the preset.
