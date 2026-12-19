# Design

## Decisions
- The point asks after `confirm_adr_conflict`, so only a confirmed conflict costs a call.
- The point never changes the record in `shadow`. #9028 labels the answers and fits the cut.

## Rejected alternatives
- Turn the point on at once: ADR 0044 requires shadow mode and a fit on 2 swapped halves.
