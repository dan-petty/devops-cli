# Proposal: give the refine judge its own small usage limits

## Why
Issue #9194. #9032 made the refine review an agent run with `search_code` and `read_file`, and ran it under the budget of an investigation (100 requests, 150 tool calls). A review used up to 77 model requests, and each request sends all earlier tool answers again. In the 24 hours to 2026-12-09, 78 review runs used 229M tokens (2.19 USD) against 4.2M tokens (0.53 USD) for 31 runs in the 48 hours before. The bare `build_agent` had no tool hooks, so the result lines logged `tool_calls=0` while the traces held about 4,700 review tool calls a day that no counter saw.

## What Changes
- `_run_review_with_tools` runs the review through `investigate()` with `UsageLimits` of `CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS` (20) and `CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS` (30), the window of the task `refine_review`, and the toolset `judge` of the row `refine`.
- `investigate()` takes `request_type` and `stage`, with the defaults `agent_run` and `analysis`. The review passes `judge` and `refine`, so its spend records keep their labels.
- The reads come from `RunTrace.tool_answers`. A review that stops with no reply logs a warning and raises `AIClientError`, so no stopped run approves an item (as a run that spent its limits raised before).
- The tools of the review are `search_code`, `list_files` and `read_file`.
- The docstring, the docs and the spec of the review say so.

## Capabilities
- Modified: `roadmap-refine/review`.

## Impact
A review stops at 20 requests, not at 100. The result line holds the real `tool_calls`, and `devops_cli_roadmap_tool_calls_total` counts the calls with the toolset `judge`. 7 days after the deploy, prompt tokens of the row `refine` are below 150M a day (234M on 2026-12-09). The judge p50 of 764 s does not change with this.

## Feasibility
- `refine_judge.py` built the agent with `build_agent` and the investigation limits, and read the answers from `result.new_messages()`.
- `investigate()` already wraps `UsageLimits`, the window guard, the tool hooks and the stop handling.

## Existing Tool Considered
pydantic-ai `UsageLimits` covers the budget, and the project helper `investigate()` wraps it with the window guard and the tool metrics. No new library is necessary.
