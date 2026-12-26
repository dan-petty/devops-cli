# Design

## Decision

The set `settled` of #11665 stays the one answer to the question which due pull requests need no new try. The read of the head runs in the round, so the round catches its error and does not add the pull request.

## Rejected alternatives

- A read of the head that gives an empty text for a closed pull request and None for a failed read. Two values that both mean "no head" are easy to mix up, and the round still has to know the difference.
- Let the failed read end the round. The next due pull requests would then get no Job for the fault of one read.
