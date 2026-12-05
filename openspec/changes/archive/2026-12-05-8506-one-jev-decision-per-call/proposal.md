# Proposal: #8506

## Why

`roadmap/decision_step.py` kept a batch layer that no caller uses (#8506). `decide_all` and `adecide_all` took a list of requests. `adecide_all` sent them through `asyncio.Semaphore` and `asyncio.gather`. Each caller sends one request: `ResolverChain._resolve` and `ResolverChain._aresolve` pass `[req]` and unpack one response.

The time limit already comes from pydantic-ai. `Agent.run_sync(timeout=)` and `Agent.run(timeout=)` raise `RunTimedOut`, and the old code changed it into a plain `TimeoutError`. Some docstrings still named the blocking portal that #8417 removed. One of them said that `ResolverChain.decide` may run in a thread with a running loop. That is false: `Agent.run_sync` raises `RuntimeError` there.

## What Changes

- `decide_all` and `adecide_all` become `decide` and `adecide`. Each takes one `DecisionRequest` and returns one `StepDecision`. The keywords `model`, `model_name`, `settings`, `timeout` and `output_type` stay.
- The gather, the semaphore, `_run_sync_one`, `_run_async_one` and the `slots` parameter go. The two `except RunTimedOut` blocks go, so a timeout raises `RunTimedOut`. `RunTimedOut` is a `TimeoutError`, so `FAILED`, `CLASS_BY_ERROR` and `jev_result_failure_class` still give the class `timeout`.
- The failure log line of the chain names `RunTimedOut` in place of `TimeoutError`.
- `CONST_ROADMAP_DECISION_STEP_CONCURRENCY` and its class entry in `tests/roadmap/test_roadmap_limit_classes.py` go. Production sends one request in each call, so the cap of 8 never limited it.
- The docstrings in `decision_step.py`, `decision_point.py` and the two test files no longer name the portal or a batch. `ResolverChain.decide` states that it calls `Agent.run_sync`, and a caller on a running loop uses `ResolverChain.adecide`.
- `decision_models.md` names `decide` and `adecide`.
- `_IntakePlanner.decide_all` in `roadmap/intake/intake.py` is another function and stays.

## Capabilities

### Modified Capabilities

- `decision-steps`: the requirement "Decision requests use one event loop and a time limit" names `decide` and `adecide`, and its one-loop scenario sends three requests in turn.

## Impact

- `src/devops_cli/roadmap/decision_step.py`, `src/devops_cli/roadmap/decision_point.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md`.
- Tests: `tests/roadmap/test_roadmap_decision_step.py`, `tests/roadmap/test_roadmap_decision_point.py`, `tests/roadmap/test_roadmap_limit_classes.py`. The model edge stays `JevFake`. No test patches a devops-cli name.

## Feasibility

- Pydantic AI 2.77.0 (pinned in `pyproject.toml`): `Agent.run_sync` and `Agent.run` accept `timeout`. `RunTimedOut` has `TimeoutError` in its MRO (checked with `python -c`).
- `git grep -w -e decide_all -e adecide_all -e CONST_ROADMAP_DECISION_STEP_CONCURRENCY` on the base finds the callers in `decision_point.py`, the two functions in `decision_step.py` and the tests that this change rewrites. It also finds `_IntakePlanner.decide_all`, the old spec text and frozen fixtures.
- One fact differs from the issue text. `decide` keeps `managed_thread_event_loop()`. Without it, each call leaves its thread loop open, and the test run fails on unraisable warnings (`test_cuts_of_another_model_give_the_fallback_and_count_model_mismatch`). The context manager closes a loop that it opened. Thus three `decide` calls from a thread with no loop use three loops. The one-loop test holds one thread loop open for the three calls, and `decide` then uses that loop and does not close it.

## Existing Tool Considered

Pydantic AI is the tool: its run timeout already gives `RunTimedOut`, and `Agent.run_sync` runs the request. The change deletes about 50 lines and adds no code. The cost is one pull request of about 15k tokens and 30 minutes.
