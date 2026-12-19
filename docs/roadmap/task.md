# The task job

The task job works one open item that has the label `type/task`. The roadmap does not plan or build such an item ([task prefix](../ROADMAP_WORKFLOW.md)): a person or an agent closes it with an evidence comment. The job has 3 steps. This page says what each step does. Steps 1 and 2 exist today (#10748, #10746).

## The 3 steps

1. **Plan.** `devops roadmap step task` picks the item and ends with the result `planned`. It makes no model call and no write. This step exists.
2. **Agent.** In the mode `on`, `devops roadmap step task` runs one agent on the item (#10746). The agent has the read tools of the investigation (`search_code`, `list_files`, `read_file`, `search_web`, the checked `fetch_page` and the research tools) and 3 GitHub read tools (#10768), and no write tool and no shell. The GitHub read tools go through the GitHub client of the session, so each call counts against `service.github_requests_per_hour`: `read_issue` (title, state, labels, body, comments), `read_pull_request` (title, state, labels, body, checks, comments, review comments and the names of the changed files) and `search_issues` (open issues and pull requests that hold the query words, at most 30). Each answer is data, passes the masker and is cut to `roadmap.task.read_max_chars` with a notice. A tool reads the repository of the item and the repositories of `service.repos` only; a read of another repository is refused with the reason and sends no request. The token of the run is not widened. The model input holds the item as data, with secrets masked, and the prompt is `ai/tasks/roadmap_task.md`. The agent returns one `TaskReply`: `finding`, `verdict` (`answered`, `partly` or `cannot_answer`), `sources` and `actions`. An action is a `comment` (`body`), a `file_issue` (`title`, `body`) or an `update_issue` (`number`, `body`); a reply with an incomplete or unknown action is refused and the model retries once. The result line holds the verdict and the reply. A stop by `roadmap.task.token_budget`, by `roadmap.task.time_limit_minutes` or by a reply that never validates ends the run with the result `stopped` and no reply, so no action is proposed. The step makes no write: the publish step does.
3. **Publish.** The step posts the evidence comment and closes the item. Not built yet.

## What makes the row due

The row `task` runs in a lane of its own, after `alternatives`. The due check (`task_candidate`) takes one item for each run: the open item with the lowest number that

- has the label `type/task` (`Item.is_task`),
- has the status `status/ready`,
- holds no claim of the family `owner/*` (`owner/service`, `owner/agent` or `owner/human`, see `roadmap/claim.py`), and
- is not stopped (`has_person_cause`).

A build item is never due. A held item is skipped, and the check takes the next one.

## Settings

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `roadmap.task.mode` | `off` | `off` creates no Workflow. `plan` and `on` create one Workflow `roadmap-task` for the item. The agent runs in `on` only; `off` and `plan` end `planned` with no model call |
| `roadmap.task.token_budget` | 4000000 | The most new tokens of one run, for the agent step |
| `roadmap.task.time_limit_minutes` | 60 | The most minutes of one run, for the agent step |
| `roadmap.task.read_max_chars` | 8000 | The most characters of one answer of a GitHub read tool |

The row creates the Workflow from the WorkflowTemplate `roadmap-task` ([#10745](https://github.com/dan-petty/devops-cli/issues/10745)). The row counts in the Service counters, so the budget of label sets of one counter is 2,500 (#10748).
