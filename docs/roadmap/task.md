# The task job

The task job works one open item that has the label `type/task`. The roadmap does not plan or build such an item ([task prefix](../ROADMAP_WORKFLOW.md)): a person or an agent closes it with an evidence comment. The job has 3 steps. This page says what each step does. The 3 steps exist today (#10748, #10746, #10747).

## The 3 steps

1. **Plan.** `devops roadmap step task` picks the item and ends with the result `planned`. It makes no model call and no write. This step exists.
2. **Agent.** In the mode `on`, `devops roadmap step task` runs one agent on the item (#10746). The agent has the read tools of the investigation (`search_code`, `list_files`, `read_file`, `search_web`, the checked `fetch_page` and the research tools) and 3 GitHub read tools (#10768), and no write tool and no shell. The GitHub read tools go through the GitHub client of the session, so each call counts against `service.github_requests_per_hour`: `read_issue` (title, state, labels, body, comments), `read_pull_request` (title, state, labels, body, checks, comments, review comments and the names of the changed files) and `search_issues` (open issues and pull requests that hold the query words, at most 30). Each answer is data, passes the masker and is cut to `roadmap.task.read_max_chars` with a notice. A tool reads the repository of the item and the repositories of `service.repos` only; a read of another repository is refused with the reason and sends no request. The token of the run is not widened. The model input holds the item as data, with secrets masked, and the prompt is `ai/tasks/roadmap_task.md`. The agent returns one `TaskReply`: `finding`, `verdict` (`answered`, `partly` or `cannot_answer`), `sources` and `actions`. An action is a `comment` (`body`), a `file_issue` (`title`, `body`) or an `update_issue` (`number`, `body`); a reply with an incomplete or unknown action is refused and the model retries once. The result line holds the verdict and the reply. A stop by `roadmap.task.token_budget`, by `roadmap.task.time_limit_minutes` or by a reply that never validates ends the run with the result `stopped` and no reply, so no action is proposed. The step makes no write: the publish step does.
3. **Publish.** In the mode `on`, code makes each write of the reply (#10747), with the App token of the permission set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` (contents read, issues write, pull requests write). A stop gives no reply, so it writes nothing. The step masks the `finding`, the sources and every action text with `redact_text` first, then writes in this order:
   1. One evidence comment on the item, with the job marker `<!-- devops roadmap task -->` and the key `task-<item>`. A rerun finds the key and adds no second comment. When the text is over the comment limit, the step sends the full text to `publish_artifact` and the comment holds its head and the key of the artifact. While `artifacts.enabled` is false, or the job `task` is not in `artifacts.jobs`, the comment holds the cut text and says so.
   2. Each action, up to `roadmap.task.max_actions`; the step skips the rest and the comment says how many. A `comment` is a second job comment with the key `task-<item>-action-<n>`. A `file_issue` creates an issue with the label `source/agent`, so intake places it; its body holds a marker of the action, so a rerun files no second issue. An `update_issue` writes its text in a marked section at the end of an open issue of the repository and keeps the old body. A rerun replaces the text between the markers in place and adds no second section; a number that is no issue is skipped with a warning.
   3. The verdict `answered` closes the item as completed. The verdicts `partly` and `cannot_answer` return the item to New (`status/new`), as `devops roadmap return` does, with the evidence comment as the return comment.

   A failure after a partial write leaves the comment keys, the issue markers and the item state, so the next run resumes and repeats no write.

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
| `roadmap.task.max_actions` | 5 | The most actions of one reply that the publish step makes |

The row creates the Workflow from the WorkflowTemplate `roadmap-task` ([#10745](https://github.com/dan-petty/devops-cli/issues/10745)). The row counts in the Service counters, so the budget of label sets of one counter is 2,500 (#10748).
