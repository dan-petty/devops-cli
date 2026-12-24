# Design

## Decisions
- The split counts model requests, because the size of a request is steady (24 KB on average) and a count needs no measurement in the process. `CONST_AI_TRACE_MODEL_REQUESTS` holds the count.
- The first `agent_step` span of a group is the root of its trace, and the later steps are its children. The root ends with the first request, so Tempo gets it early. A root that ends last is the span that a large trace loses.
- `for_run` returns a new `StepTraces`, so two runs of one agent do not share a count. A follow-up turn of the implement agent is a new run.
- The `invoke_agent` span stays in the trace of the job, so that trace shows each run, its time and its tokens.
- An agent that makes one request, such as a decision step, keeps its spans in the trace of its row. Its size does not grow.

## Rejected alternatives
- A higher `max_bytes_per_trace`: the largest trace was 4.0 MB, and `roadmap.implement.max_requests` permits 500 requests, about 12 MB. The limit also bounds the memory of a search (`k8s/otel/tempo-values.yaml` of the environment, #6616).
- A collector filter for the `redis` and `router` spans of the gateway only: they hold 15 % of the bytes of the 18 traces, and an owner comment on #10947 measured that this brings only 2 of 8 traces below the limit.
- A trace for each phase of a job: the jobs of one `stage_plan` run and of one `implement_coder` run each filled the limit, with 40 and 35 requests stored.
- `include_message_history=False`: Tempo already cuts each attribute at 2,048 bytes, so `gen_ai.input.messages` holds 5 % of the bytes of the 18 traces, and a run without it still grows with each request.
