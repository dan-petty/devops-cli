# Design

## Decisions

### A stream of a gateway call gives no deadline to its caller

pydantic-ai 2.81.0 sets a deadline on the stream that `model.request_stream` gives, with `stream_under_deadline` (`pydantic_ai/models/_request_timeout.py:267-279`). The stream must be unread then (`pydantic_ai/models/__init__.py:3632`). A model that sends through other models gives no deadline, "as `FallbackModel` does" (`pydantic_ai/models/__init__.py:1471-1476`, `pydantic_ai/models/fallback.py:543-545`).

`GatewayCallModel` sends a stream through a `FallbackModel`, which reads the first event before it gives the stream (`pydantic_ai/_fallback.py:566-584`). So `GatewayCallModel._start_request_deadline` gives `None` for a stream. For a call that is not streamed, it gives the deadline of the chat model, as before: the agent graph holds that deadline over the whole `request` (`pydantic_ai/_agent_graph.py:2941-2945`).

### Each send of a stream gets the deadline of the call

`GatewayCallModel.request_stream` starts the `request_timeout` deadline of the call once. It makes a `FallbackModel` of `ai.max_retries` + 1 sends. Each send is a private `WrapperModel`, `_Send`, around the chat model. `_Send._start_request_deadline` starts the deadline of the chat model, with a new `first_event_timeout` end, and puts the `request_timeout` end of the call in it (`dataclasses.replace` on the frozen `RequestDeadline`, `pydantic_ai/models/_request_timeout.py:64-80`).

The `FallbackModel` opens each send under that deadline and sets it on the unread stream of the chat model (`pydantic_ai/models/fallback.py:460-471`). So the deadline of the call covers every send, the wait for each first event and the read of each later event. `first_event_timeout` starts again for each send (#6000).

Proof:

- `test_one_deadline_covers_every_send_of_a_call` passes for a stream that opens lazily and for one that the agent opens early: the second send times out at 0.5 s after 2 sends.
- `test_a_stream_that_stalls_after_its_first_event_ends_at_the_call_deadline` passes for both: a stream that stops for 5 s after its first event raises `ModelRequestTimeout` with `setting == "request_timeout"` and the timeout 0.3 s.
- The 4 tests of `first_event_timeout` in `tests/ai/models/test_gateway_call.py` pass with no change.

## Rejected alternatives

- Keep pydantic-ai on 2.80.0 and pydantic-ai-harness on 0.80.0. Rejected: the defect is in devops-cli. pydantic-ai 2.80.0 has the same assertion (`pydantic_ai/models/__init__.py:3602` of 2.80.0) and the same early open of a stream for a `compact_history` hook (`_agent_graph.py:5293` of 2.80.0). The pin hides the cause, and the next capability with a `compact_history` or an `on_model_request_error` hook brings the failure back.
- Give `None` for a stream and hold the deadline of the call only around the open of the `FallbackModel` stream in `request_stream`. Rejected: the read after the first event then has only the deadline of the last send, which starts with that send. A call with a failed first send could then run past `request_timeout`, which the requirement "One deadline over all sends of a gateway call" forbids.
- Wrap the iterator of the stream that the `FallbackModel` read, with `RequestDeadline.iterate`. Rejected: it writes `StreamedResponse._event_iterator`, a private field. `_ContinuationStreamedResponse.prime` reads that field as a `PeekableAsyncStream` (`pydantic_ai/models/_continuation.py:617-621`), and a wrapper would hide it.
- Remove `ClearToolResults` from `Coder` in `_build_agent`. Rejected: the roadmap jobs need it to clear old tool results, and the defect stays for any other capability with a `compact_history` hook.
