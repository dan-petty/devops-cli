# Design

## Decisions

- Send the setting of the task, with no default in the code, so one place chooses the effort.
- A ladder tier takes the task `implement`, because the ladder belongs to that job.

## Rejected alternatives

- `ai.reasoning_effort` for all tasks: it would also change the DeepSeek and local jobs.
- A constant `high` for each Claude group: Haiku has another default, and the owner chooses the value.
