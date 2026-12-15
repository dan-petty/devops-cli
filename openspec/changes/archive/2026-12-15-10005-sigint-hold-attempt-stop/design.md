# Design

## Decisions
- Use `SigintHold.start()` around `_stop_seam_children(signal.SIGTERM)` in `_raise_killed` and call `hold.restore()` in `finally` so the original `SIGINT` handler is restored without re-raising `KeyboardInterrupt` ahead of `raise AttemptKilled`.

## Rejected alternatives
- Calling `hold.release()` instead of `hold.restore()`: rejected because re-raising `SIGINT` inside `finally` would replace `AttemptKilled` with `KeyboardInterrupt` and hide the SIGTERM kill classification.
