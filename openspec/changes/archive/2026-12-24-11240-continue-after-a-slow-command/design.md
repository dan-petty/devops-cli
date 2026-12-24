# Design: #11240

## Decisions
- **`fail_timed_out_calls` changes only a `TimeoutError` of the file and shell tools of `Coder`.** The harness gives each `WorkspaceError` to the model as a failed call, except `WorkspaceUnavailableError`, which ends the run. The hook gives a failed call for the one error that the harness does not know. A failed call uses the request limit, the tool call limit and the time of the run, so a workspace that never answers still ends the run.
- **The callers of the agent catch `WorkspaceError` and `OSError`.** These errors are not `AgentRunError`, so they went through both callers. `_Conversation.turn` gives the class `ci_infra` directly, because it knows the cause. The rules of `classify_failure` read the text `Resource temporarily unavailable` of a refused process start as `provider`. `run_stage_agent` ends as `ci_infra`, or as `setup` before the agent is ready, and writes the text of the error to the log.

## Rejected alternatives
- **Start the agent run again after a `TimeoutError`.** Rejected: a new run loses the edits and the context of the run.
- **Give each `OSError` of a tool to the model.** Rejected: an error such as `Too many open files` does not go away, and the model cannot correct it.

## Risks
- `_SPAWN_GRACE` is a private name of pydantic-ai. The tests set it to 0 s to get the real error, so an update that renames it fails these tests.
