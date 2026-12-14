# Change: Test Job Agents on the Gateway Model

## Why

The implement and stage agent unit tests previously ran only scripted `FunctionModel` or `TestModel` stacks. When a harness update broke `GatewayCallModel` stream deadline handling (#9837), CI passed while live implement and stage jobs failed.

## What Changes

- Add `test_implement_agent_runs_a_tool_turn_on_the_gateway_model` in `tests/roadmap/phases/test_roadmap_phase_agent.py`.
- Add `test_stage_agent_runs_a_tool_turn_on_the_gateway_model` in `tests/roadmap/stage/test_roadmap_stage_agent.py`.
- Both tests resolve the gateway model through `get_task_model` against a fake HTTP gateway serving a tool call and a final reply.

## Impact

- Affected tests: `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/roadmap/stage/test_roadmap_stage_agent.py`.
- No production code or spec deltas required; existing gateway-call and job-agent specs govern the behavior.
