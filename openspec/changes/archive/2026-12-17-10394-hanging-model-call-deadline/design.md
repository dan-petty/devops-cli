# Design

## Decisions

Freeze only the wall clock. The product reads `datetime.now` for the time left, and the timeout of the model call runs on the monotonic clock, so the timeout still fires.

## Rejected alternatives

A longer real deadline alone. The setup time still takes part of it, so a slower host fails again.
