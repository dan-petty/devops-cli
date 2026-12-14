# Design: Gateway Model End-to-End Job Agent Tests

## Context

Both `implement` and `stage` jobs run stock `Coder` capabilities (`LocalWorkspace`, `ClearToolResults`, `DetectLoops`) over `GatewayCallModel`. A test that uses `TestModel` or `FunctionModel` bypasses `GatewayCallModel` and the OpenAI SSE stream layer.

## Decisions

- Resolve the real task model via `get_task_model("implement", settings=settings)` and `get_task_model("stage", settings=settings)` with `provider = "gateway"` and `gateway_url = "http://example.com:4000/v1"`.
- Serve two OpenAI chat completion replies through `web: WebFake` and `as_requested(...)`: first a `read_file` tool call on `note.txt`, then the text `"done"`.
- Run `_build_agent` through `_Conversation.turn` and `build_stage_agent` through `agent.run_sync`, asserting `"done"` and 2 gateway sends.
