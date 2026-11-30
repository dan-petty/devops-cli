# Design

## Decisions

- Name the bare group `claude-sonnet-5-5`. The pydantic-ai bridge gives the Claude request profile to that name only (#7910).
- Change the six plan and implement tasks and the ladder. `fix_checks` has its own task and stays on DeepSeek.
- Keep `context_window` 256,000 and each limit, so the model is the one variable.
- Keep the gateway fallback to `deepseek-v4.1-flash-1017`.

## Rejected alternatives

- `anthropic/claude-sonnet-5-5`: the gateway accepts the name, but the agent then sends a forced tool choice, which Sonnet refuses, and the fallback hides it (#7910).
- An override in the environment repository: the template holds the model of each job.
- A second ladder tier on DeepSeek: the gateway fallback already covers a provider failure.
