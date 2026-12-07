# Design

## Decisions

### Delete the line, add no check

No open tool reports an identical duplicate, and a drift between two pins already fails `uv lock --check`. A duplicate check would cost more than the one-line fault.

## Rejected alternatives

- Add pyproject-fmt. Rejected: its documentation names no duplicate removal for dependencies, and it sorts the list again.
