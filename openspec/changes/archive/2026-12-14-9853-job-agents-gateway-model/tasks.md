## 1. Tests

- [x] 1.1 Add gateway-model tool-turn test for `_build_agent` through `_Conversation.turn` in `tests/roadmap/phases/test_roadmap_phase_agent.py`.
- [x] 1.2 Add gateway-model tool-turn test for `build_stage_agent` on `get_task_model("stage")` in `tests/roadmap/stage/test_roadmap_stage_agent.py`.

## 2. Verification

- [x] 2.1 Verify both tests pass on `main` and both fail with `AssertionError: The request deadline must be set before the stream is iterated` when `GatewayCallModel._start_request_deadline` returns a deadline for a stream.
