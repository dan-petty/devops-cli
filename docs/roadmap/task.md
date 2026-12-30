# The task job

The task job works one open item that has the label `type/task`. The roadmap does not plan or build such an item ([task prefix](../ROADMAP_WORKFLOW.md)): this job, a person or an agent closes it with an evidence comment. The job has 3 steps (#10748, #10746, #10747). This page says what each step does.

## The 3 steps

1. **Plan.** `devops roadmap step task` picks the item. In the modes `off` and `plan` it ends with the result `planned` and makes no model call and no write. In the mode `on` it reads the due check again, because a Workflow can wait for its lane while a person takes the item. An item that is not due any more ends with the result `not_due`.
2. **Agent.** In the mode `on`, `devops roadmap step task` runs one agent on the item (#10746), in a clone of the repository of the item (#11368). The agent has the read tools of the investigation (`search_code`, `list_files`, `read_file`, `search_web`, the checked `fetch_page` and the research tools) and 3 GitHub read tools (#10768), and no write tool and no shell. The web tools take the limits `roadmap.task.page_fetch_max` page fetches and `roadmap.task.max_search_queries` searches of one run (#12081). The GitHub read tools go through the GitHub client of the session, so each call counts against `service.github_requests_per_hour`: `read_issue` (title, state, labels, body, comments), `read_pull_request` (title, state, labels, body, checks, comments, review comments, submitted reviews with their state and head, and the names of the changed files) and `search_issues` (issues and pull requests that hold the query words, at most 30; it finds open items, or closed or merged ones of a period, and can filter by one label, #12130). An answer holds the title, the body and the comments of the accounts that the jobs trust only (`roadmap/trust.py`), because the reply becomes writes and any account can write on a public repository. It says what it leaves out. For a pull request of another account it gives the count of files and checks and no name, because the branch sets those names. Each answer is data and passes the masker before the cut. It holds at most `roadmap.task.read_max_chars` characters and 240 lines, plus notices. A long issue or pull request comes in pages, so a long body hides no comment (#11632). A cut answer ends with the call that reads the next lines, such as `read_issue(number=7, start_line=61)`. It also gives the count and the call of each part that it did not reach: the changed files, the checks, the comments, the review comments and the reviews. A tool reads the repository of the item and the repositories of `service.repos` only; a read of another repository is refused with the reason and sends no request. The token of the run is not widened. The model input holds the item, the cap of actions and the open issues that an earlier run of the item filed as data, with secrets masked, and the prompt is `ai/tasks/roadmap_task.md`. The agent returns one `TaskReply`: `finding`, `verdict` (`answered`, `partly` or `cannot_answer`), `sources` and `actions`. An action is a `comment` (`body`), a `file_issue` (`title` of at most 256 characters, `body`) or an `update_issue` (`number`, `body`); a reply with an incomplete or unknown action, with a title that the later jobs leave out (no Conventional Commit type, or a summary over 60 characters), with a finding of less than 30 characters, or with the verdict `answered` or `partly` and no source is refused, and the model answers again. The result line holds the verdict and the reply. The token budget counts new tokens: the output, and the input that no cache of the provider served. After 80% of the token budget or of the time, the run offers no tool, so the model answers from what it read. A stop by `roadmap.task.token_budget`, by `roadmap.task.time_limit_minutes` or by a reply that never validates ends the run with the result `stopped` and no reply, so no action is proposed. The step makes no write: the publish step does. A rate limit, a failed call of the model, a fault of the network or of a server, or a Valkey that does not answer ends the command with exit code 75 (`is_transient_fault`), and the Workflow runs the pod again, at most 3 times.
3. **Publish.** In the mode `on`, code makes each write of the reply (#10747), with the App token of the permission set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` (contents read, issues write, pull requests write). A stop gives no reply, so it writes one comment with the reason and returns the item to New, with no finding and no action. The step masks the `finding`, the sources and every action text with `redact_text` first. Each run has an id of its own, and each comment and issue of the run holds it. The step writes in this order:
   1. One evidence comment on the item, with the job marker `<!-- devops roadmap task -->` and the key `task-<item>`. A new try of the write finds the key and adds no second comment. When the text is over the comment limit, the step sends the full text to `publish_artifact` and the comment holds its head and the key of the artifact. While `artifacts.enabled` is false, or the job `task` is not in `artifacts.jobs`, the comment holds the cut text and says so.
   2. Each action, up to `roadmap.task.max_actions`. The step does not make an action over that cap, or an `update_issue` whose number is no open issue. The evidence comment then holds the full text of that action and the reason, and the item stays open, also with the verdict `answered`. A `comment` is a second job comment with the key `task-<item>-action-<n>`. A `file_issue` creates an issue with the label `source/agent`, so intake places it; its body holds a marker of the action and of the run, so a new try files no second issue. An `update_issue` writes its text in a marked section at the end of an open issue of the repository and keeps the old body. The section holds one entry for each task item, so a rerun replaces the entry of its own item only and keeps a note above the first entry. No text of the model holds an HTML comment, because each marker of a job is one.
   3. The verdict `answered` closes the item as completed when each action was made and the item has no open sub-issue. The verdicts `partly` and `cannot_answer` return the item to New (`status/new`), as `devops roadmap return` does, with the evidence comment as the return comment. The return records the hash of the text that the run read (`task.body_hash`).

   A transient fault of one write is tried again at most 3 times, after 10, 20 and 40 seconds, with the same reply. When the fault stays, the run ends and the item stays due. The next run has another reply and another id, so it writes its own comment and issues: no item closes with the finding of an earlier run. When GitHub refuses a write for another reason, or the provider refuses the model request itself (HTTP 400, 413 or 422), the step writes one comment with that reason and returns the item to New, and the same text is not due again. A refused key or a spent budget ([model budget](model-budget.md)) is no fault of the item: the run fails with no comment, and the item runs again after 24 hours.

   When a person took the item or changed its Status during the run, the step writes the comment and the actions, and does not close or return the item. When a person changed the text, the item returns to New and is due again, also after the verdict `answered` ([ADR 0042](../adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)).

## What makes the row due

In a sweep, the row `task` runs second, after `recover`: it only submits a Workflow, so it runs before the rows that can use up the deadline or the request window of the sweep. The due check (`runnable_tasks`) takes the open items, the lowest number first, that

- have the label `type/task` (`Item.is_task`),
- have an author that the jobs trust (`is_trusted`, see `roadmap/trust.py`),
- have the status `status/ready`, or the status `status/new` and a text that no run ended on,
- hold no claim of the family `owner/*` (`owner/service`, `owner/agent` or `owner/human`, see `roadmap/claim.py`),
- are not stopped (`has_person_cause`),
- are no tracker (`Item.is_tracker`): the sub-issues deliver a tracker, and
- depend on no open issue (`open_dependency`), placed by intake or not. A quoted title names no issue of an outside account, because any account can copy a title.

A build item is never due. Refine gives no proposal to a task item, so a New item needs no `status/ready` (#11368). After a run that left the item open, the same text is not due again. Edit the text, or set `status/ready` for one more run. To get another answer after the job closed the item, reopen it. A task item that the task job itself filed is due with `status/ready` only, so a task starts no chain of tasks. The [inbox](inbox.md) lists each task item that waits for a person, in the class `task`.

Each round creates at most one Workflow for each repository, and none while a task Workflow of the repository runs. A failed Workflow holds its item for 24 hours, and the round takes the next item. Then the row deletes the failed Workflow and runs the item again.

## Alert issues

The incident step opens one issue for each alert. Most of these issues need a cause and not a code change. So the task job looks for the cause before refine plans the issue (#12183). The code is in `roadmap/alert_due.py`, `roadmap/alert_tools.py`, `roadmap/alert_agent.py`, `roadmap/alert_publish.py` and `roadmap/steps/alert.py`.

**What is due.** An open, New issue that the incident step wrote and that nobody claims, when no run gave a result for its current episode. The alert has a new episode when it starts again on the same open issue. The row submits an alert issue before a task item. Refine leaves the issue until the result, for at most 6 hours after the issue opened. So a run that fails, or a day with no runs left, holds no issue for longer.

**Private repositories only.** A run starts only when GitHub says that the repository of the issue is private. The step reads this at the start and again before the comment. When the repository is public, or the read fails, the step writes nothing and ends with the result `not_private`.

**What the agent reads.** It has the repository tools and the GitHub read tools of the task job, and 3 live reads: `query_metrics` (Prometheus), `read_logs` (Loki) and `list_alerts` (Alertmanager). A read covers at most 48 hours, 20 series or 200 log lines, and `roadmap.task.read_max_chars` characters. Each answer passes the masker before the cut. The model names a query and never an address. The run has no web search and no page fetch, because a log line can hold words of an outside account, and hidden text must have no way to send data out. It has no shell and no write tool. The masked answers go to the model provider of the task `task`, as the answers of each tool do.

**What code writes.** Code runs each cited query again, on the same time window. The comment marks each one `holds`, `no data` or `failed`. The comment also gives the cause, one next step, the sources, what the run did not check, the tokens and the cost. The next step is one of these:

- `no_change`: the cause is known and over. Refine gives it as the reason that no change is built.
- `fix`: a file must change. The comment names the place, and refine plans the change. When no cited query holds in the second run, code changes this step to `unknown`.
- `person`: a person must act. The issue gets the label `owner/human`.
- `unknown`: the evidence shows no single cause.

No run closes an issue: the quiet-alert rule of the incident step does that. One episode gets one comment, also when the pod starts again.

**Modes.** `roadmap.task.alerts.mode` is `off`, `shadow` or `on`. In `shadow`, the run writes the text of the comment to its result line in the pod log, records the episode on the issue, and refine does not wait. Set `shadow` after the ingress policies of the environment admit the pods of `roadmap-task` to Prometheus, Alertmanager and Loki. Set `on` after a replay on 10 closed alert issues with a known cause names the right cause in at least 8 of them.

## How to hold an item or stop the row

- To hold one item, give it the label `owner/human`.
- To stop the row, set `roadmap.task.mode` and `roadmap.task.alerts.mode` to `off` in `k8s/devops/configmap.yaml`. Each one stops its own kind of item.

## Settings

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `roadmap.task.mode` | `off` (`on` in the cluster) | `off` creates no Workflow. `plan` and `on` create one Workflow `roadmap-task` for the item. The agent runs in `on` only; `off` and `plan` end `planned` with no model call |
| `roadmap.task.token_budget` | 4000000 | The most new tokens of one run, for the agent step. Cached input does not count |
| `roadmap.task.time_limit_minutes` | 60 (30 in the cluster) | The most minutes of one run, for the agent step. The run checks it before each model request, so the last request can end later. A wait for a full GitHub request window does not count. The deadline of the Workflow (3,600 seconds) leaves the time for that request and the writes only when there was no such wait. When a request meets a full window later than 55 minutes after the start, the step ends with exit status 75. When the deadline comes first, the Workflow stops the pod. The item stays due in both cases |
| `roadmap.task.read_max_chars` | 8000 | The most characters of one answer of a GitHub read tool |
| `roadmap.task.max_actions` | 5 | The most actions of one reply that the publish step makes |
| `roadmap.task.page_fetch_max` | 30 | The most page fetches of one run |
| `roadmap.task.max_search_queries` | 40 | The most web searches of one run |
| `roadmap.task.alerts.mode` | `off` | The run on an alert issue: `off`, `shadow` or `on` |
| `roadmap.task.alerts.token_budget` | 1000000 | The most new tokens of one alert run |
| `roadmap.task.alerts.time_limit_minutes` | 15 | The most minutes of one alert run |
| `roadmap.task.alerts.max_runs_per_day` | 10 | The most alert runs of one repository in 24 hours |

The row creates the Workflow from the WorkflowTemplate `roadmap-task` ([#10745](https://github.com/dan-petty/devops-cli/issues/10745)). The row counts in the Service counters, so the budget of label sets of one counter is 2,500 (#10748).
