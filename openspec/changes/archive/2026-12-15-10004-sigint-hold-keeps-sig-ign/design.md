# Design

## Decisions
- Treat `signal.SIG_IGN` the same as `None` in `SigintHold.start()` so no Python handler replaces `SIG_IGN`; `SIGINT` is already ignored for the block and children inherit `SIG_IGN` across `exec()`.

## Rejected alternatives
- Re-setting `SIG_IGN` in `preexec_fn`: rejected because `preexec_fn` is unsafe in multithreaded processes and unnecessary when `SigintHold` leaves `SIG_IGN` untouched.
