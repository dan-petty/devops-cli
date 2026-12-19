# Design

## Decisions
- The marker sets a not-before time. The alert-quiet check and the 24 hour rule stay.
- The latest marker of `OWNER`, `MEMBER` or `COLLABORATOR` wins. Any other marker has no effect.

## Rejected alternatives
- A label with a date: each date needs a new label.
- A marker from any commenter: any user could delay the close.
