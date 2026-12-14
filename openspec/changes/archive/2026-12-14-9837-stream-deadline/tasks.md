# Tasks

## Criteria

- A test fails on main and passes with the fix: a streamed gateway call of an agent with a `ClearToolResults` capability gives the reply.
- A test: a stream that stops after its first event ends at the `request_timeout` deadline of the call, with and without a `ClearToolResults` capability.
- A test: one deadline covers every send of a streamed call, with and without a `ClearToolResults` capability.
- After the release, a stage job and an implement job end with success.

## 1. A streamed gateway call gives its deadline to each send

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/ai/models/test_gateway_call.py`. `test_a_stream_that_the_agent_opens_early_reads_the_reply` streams a call of `devops-coder` with a `ClearToolResults` capability and expects the reply after 1 send. `test_a_stream_that_stalls_after_its_first_event_ends_at_the_call_deadline` expects `ModelRequestTimeout` with the setting `request_timeout` and the timeout 0.3 s, with and without the capability. `test_one_deadline_covers_every_send_of_a_call` runs with and without the capability.
  - Verification: `$ uv run pytest -q -p no:randomly tests/ai/models/test_gateway_call.py`
- [x] 1.2 In `src/devops_cli/ai/models/gateway.py`, make `GatewayCallModel._start_request_deadline` give `None` for a stream. Add the private `WrapperModel` `_Send`, whose `_start_request_deadline` puts the `request_timeout` end of the call in the deadline of the chat model. Make `request_stream` start the deadline of the call and send through a `FallbackModel` of `_Send` models. Delete the attribute `_streams`. Update the docstring of the module.
  - Verification: `$ uv run pytest -q -n 4 tests/ai tests/roadmap`

## Workflow follow-up

- The log of a failed job has no traceback. #9842 tracks that third bullet of the proposed fix of #9837.
- A gateway model inside a cascade `FallbackModel` gets no stream deadline. This is older than this change, and #9843 tracks it.
- Pending an agent: after the release that holds this change, run `kubectl get jobs -n devops` and find a stage job and an implement job that ran on that release. Post one comment on #9837 that names both jobs, their image tag and their status `Complete`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
