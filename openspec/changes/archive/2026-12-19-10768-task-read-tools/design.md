# Design

## Decisions
- `TaskGitHubTools` (`roadmap/task_github.py`) wraps the session and calls read methods of the client only.
- `task_tools` and `run_task_agent` take an optional `github` argument; `devops roadmap step task` sets it.
- Each answer passes `redact_text` and `cut_with_cap` with `roadmap.task.read_max_chars`.
- A repository outside the item repository and `service.repos` gets a refused answer before any request.

## Rejected alternatives
- A `gh` subprocess: the rules forbid it, and the session already charges the budget.
- A fixed constant for the size limit: the issue asks for a setting.
