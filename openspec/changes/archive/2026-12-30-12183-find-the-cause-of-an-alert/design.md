# Design

## Decisions

- **The row `task` takes the alert issue, and no new row exists.** The Workflow, its lane, its retry and its GitHub token stay as they are. `task_cmd` sends an alert issue to `run_alert` and each other item to `run_task`.
- **The episode is in the job record of the issue.** `task.alert_episode` holds the start time that the newest comment of the incident step names, or `first`. The incident step also comments the start of the episode that opened the issue, so a start before the issue opened counts as `first`.
- **Private repositories only, read twice.** The comment quotes logs. `is_private` gives false when the read fails. The step reads it at the start and right before the write, because a run takes minutes.
- **No web tool, by construction.** `alert_tools` has no parameter for the web tools. A log line can hold the text of an outside account. A run that reads live data and can fetch a page could send that data out in a URL.
- **The model names a query and never an address.** The addresses come from the settings, and the HTTP entry point checks each connect.
- **Code runs each cited query again.** `AlertReads.started` fixes the end of the window, so the second run reads the same data. A query with no data is no evidence, and a `fix` with no evidence becomes `unknown`.
- **Refine waits at most 6 hours.** A failed Workflow holds its item for 24 hours, and a day can have no runs left. An alert must not wait for that long.
- **`shadow` records the episode.** The mode writes no comment. Without the record, the row would start the same run in each sweep.

## Rejected alternatives

- **Run the commands that refine writes.** `refine.agent_command` holds shell commands from a model. A job that runs them needs a shell with cluster access.
- **File each alert as a `type/task` issue.** An alert then has two issues. A task item also gets no plan when the cause needs a code change (`src/devops_cli/roadmap/incident.py`, the comment on `fix` in `_warning_alert_signal`).
- **Read Prometheus through the proxy `agent-egress`.** The stage pod uses it because its agent container has a shell (`docs/CLUSTER.md`, Public hosts of the agent pods). The task pod has none. The grade-check pod reads Prometheus directly too (`k8s/devops/networkpolicy-grade-check.yaml`).
- **HolmesGPT.** See the proposal.

## Risks

- The network policy admits the task pod to the write paths of Prometheus and Alertmanager too. The code of the pod sends only GET requests there.
- The masker removes the secrets that its patterns know. A log line with another secret can reach the model provider and the private issue.
- A wrong cause reads as true. The second run shows only that a query gives data, not that it proves the cause. The mode `shadow` and the replay come first for this reason.
