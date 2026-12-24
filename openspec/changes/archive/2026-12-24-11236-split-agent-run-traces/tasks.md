# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the capability and of the five places that build an agent with a tool loop
  - Verification: `$ uv run pytest -n 4 tests/ai/agents/test_step_traces.py tests/roadmap/test_roadmap_alternatives_item_trace.py`
- [x] 1.2 Add `StepTraces` and give it to the implement agent, the stage agent, `investigate`, the research judge and `devops ai chat`
  - Verification: `$ uv run pytest -n 4 tests/ai/agents/test_step_traces.py tests/telemetry/test_library_spans.py tests/roadmap/stage/test_roadmap_stage_agent.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/refine/test_roadmap_refine_investigation.py`

## 2. Documents

- [x] 2.1 Describe the traces of an agent run in `docs/TELEMETRY.md`
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- Pending an agent: 24 h after the release is live, run `uv run devops k8s logs --query 'max by (trace) (max_over_time({namespace="otel"} |= "TRACE_TOO_LARGE" | logfmt | unwrap totalSize [24h]))' --metrics` and read `sum by (reason) (increase(tempo_discarded_spans_total[24h]))`. Post on #11236 the number of traces and of discarded spans, against 19 traces and 48,500 spans before the change. No trace that started after the release holds an `agent_step`, `invoke_agent` or `chat` span.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
