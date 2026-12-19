# Design: #10638

`failed_result` returns `stopped` for a stop of the Service, `held` for `SharedStateUnavailableError` and `error` for any other error. The worker keeps the `error` log line and the span error status, and it skips `_count_round_failure` for the held round.

Rejected: a new result name `unavailable`. The worker already uses `held` for a round that the pause holds.
