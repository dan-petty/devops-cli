# Design

## Decisions

- **The exec timeout is the curl bound plus a named margin.**: The exec call must outlast curl so that curl reports its own result. The margin covers the start of the exec stream, which the curl clock does not count.
- **The curl bounds stay at `DEFAULT_PROBE_CONNECT_SECONDS`.**: The retry loop in `_measure_http` counts on short attempts, so a longer curl bound would change its pace.

## Rejected alternatives

- **Raise `--max-time` and keep the exec timeout equal to it.**: The two timers would still fire at the same moment.
- **Catch `subprocess.TimeoutExpired` in `_request_from_pod`.**: It hides the cause and gives no curl exit code. The fix at the cause is a timeout with headroom.
