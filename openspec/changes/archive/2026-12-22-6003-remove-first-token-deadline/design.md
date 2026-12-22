# Design

## Decisions
- Remove the client first-token deadline for all gateway groups (hosted and local) so `ai.request_timeout_seconds` is the only outer client deadline.
- Keep `failed_before_first_event` for `connect`/`pool`, in-stream error frame, cut stream, and empty stream.
- Prove removal with unit tests: SSE keep-alive-only stream raises `ModelRequestTimeout` with `setting == "request_timeout"` at `request_timeout`, and defaults/settings/bridge hold no first-token deadline.

## Rejected alternatives
- Keep the client deadline for local groups only: the client does not know which group is local, and queued local calls are not faults.
- Remove both client deadlines: removes the outer guard above the router timeout.
