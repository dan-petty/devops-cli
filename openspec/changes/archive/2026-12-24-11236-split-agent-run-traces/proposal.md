# Proposal: #11236

## Why
The alert `TempoDiscardedSpansHigh` fires again and again: Tempo discarded 7 % to 17 % of the spans that it received. In the 24 h to 2026-12-24T13:57Z, 19 traces were over the limit of 1 MB. Each of the 18 that Tempo could return is the trace of one agent run job: stage, implement, fix-checks or resolve. The end of each run is lost. The root span ends last, so each of the 7 fix-checks traces lost its root span. The alert of #10947 had the same cause, and the merged change of #10947 covers only the git reads of refine.

## What Changes
- The new pydantic-ai capability `StepTraces` runs the model requests and the tool calls of an agent run in `agent_step` spans outside the trace of the job. Each run starts a new trace for every 20 model requests.
- The root span of each of these traces has one span link to the `invoke_agent` span, which stays in the trace of the job.
- The agents that call tools in a loop have it: implement and fix-checks, stage, each investigation (refine, its review, alternatives, resolve and the task agent), the research judge and `devops ai chat`.

## Capabilities
- `library-spans`: where the spans of an agent run go.
- `roadmap-service-spans`: which work the trace of a row, an item or a command holds.

## Impact
The trace of a job shows no model request of these agents. The TraceQL query `{ link:traceID = "<trace id>" }`, with the id of the trace of the `invoke_agent` span, finds them. A log line that a tool writes carries the trace id of its step. No metric of devops-cli changes, and the Tempo limit stays. Where Tempo makes span metrics, they get series for `agent_step`. The gateway spans follow the `traceparent` of their request, so they move with it.

This change fits one pull request.

## Feasibility
- One model request, with its tool calls and its gateway spans, takes 24 KB on average (482 requests of 18 traces, OTLP protobuf). A run of about 40 requests alone fills the limit, so a split at the phases of a job is not enough.
- The largest group of 20 requests in these traces took 593 KB, which leaves 40 % of the limit free. A group of 40 took 956 KB.
- pydantic-ai 2.83.0 documents `RunInstrumentation.open_span(parent=None, links=...)` as the root of a new trace, and `SpanReference` as a parent that can have ended. A run against its real instrumentation gave one linked trace for each group.
- A search of the live Tempo with `link:traceID` on `service.row` spans returned their traces.

## Existing Tool Considered
The spans come from the public capability API of pydantic-ai, which has no option that splits a run. The capability costs about 25 lines of code and 10,000 tokens, and it deletes no internal code.
