# Design

## Decisions

- Test `state.end is None`, not truth. The type of `end` is `StageJobExit | None`, and the member `RESULT` is 0.

## Rejected alternatives

- Make `StageJobExit.RESULT` non-zero. The exit code of the Job must be 0 for a result.
