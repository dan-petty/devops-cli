# Proposal: find the cause of an alert before it is planned

## Why

The incident step opens one issue for each alert, and the roadmap treats the issue as a code change (#12183). From 2026-12-18 to 2026-12-30 it opened 156 issues, and for 53 of them refine wrote that "an agent runs these commands". No job runs them. No pull request mentions 47 of these 53 issues: the answer was often a cause, a repair somewhere else or an alert that ended.

The task job already investigates, reports and has limits. It cannot read metrics or logs, and it takes only items with the label `type/task`.

## What Changes

- The row `task` takes an open, New alert issue that has no result for its current episode, before a task item.
- The run gets 3 read tools, `query_metrics`, `read_logs` and `list_alerts`, with the repository and GitHub read tools. It gets no web tool.
- A run starts and writes only when GitHub says that the repository is private.
- Code runs each cited query again and writes one comment with the cause, the evidence, what was not checked, one next step, the tokens and the cost.
- Refine waits for the first result, at most 6 hours, and reads it.
- Settings `roadmap.task.alerts.*`: the mode (`off`, `shadow`, `on`), the tokens and the minutes of a run, and the runs of a day. The mode stays `off` in this change.
- Fits one pull request. One pull request in the environment repository opens the network path.

## Capabilities

### New Capabilities

- `roadmap-alert-investigation`: which alert issue gets a run, what the run may read, how code checks its evidence, and what it writes.

### Modified Capabilities

None.

## Impact

- Source: `src/devops_cli/roadmap/alert_due.py`, `alert_tools.py`, `alert_agent.py`, `alert_publish.py`, `steps/alert.py`, `run.py`, `refine/refine.py`, `src/devops_cli/commands/roadmap_step_task.py`.
- Prompts: `src/devops_cli/ai/tasks/roadmap_alert.md`, and one more input in the two refine prompts.
- Manifests: `k8s/devops/networkpolicy-roadmap-task.yaml`, the Prometheus address in `workflowtemplate-roadmap-task.yaml`, and the mode in `configmap.yaml`.
- Documents: `docs/roadmap/task.md`, `docs/roadmap/refine.md`, `docs/guidelines/sre.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `k8s/README.md`.
- The masked metric and log answers go to the model provider of the task `task`. The masker removes the secrets that its patterns know, and nothing else.

## Feasibility

- `PrometheusClient.query_range` and `execute_loki_query` read both services today, and `fetch_alertmanager_alerts` reads the alerts for the incident step.
- `investigate()` runs an agent with a given set of tools, and `run_budget()` ends it at a token or a time limit.
- `store.repository_is_private()` reads the visibility from GitHub, and raises when the read fails.
- Not checked: the quality of the answers. That needs the live cluster and its model gateway. The replay on 10 closed alert issues is the gate before the mode `on`.

## Existing Tool Considered

[HolmesGPT](https://holmesgpt.dev) (Apache 2.0, CNCF Sandbox), documentation read on 2026-12-30. It investigates alerts with read-only toolsets for Prometheus, Loki, Alertmanager and Kubernetes, has an HTTP API with a JSON schema for the answer, and works with an endpoint of the OpenAI form.

| | HolmesGPT | The task job with 3 more tools |
| :--- | :--- | :--- |
| Reads of metrics, logs, alerts | Built in, many more sources | 3 tools on clients that exist |
| Runs as | One more server pod (1,024 MiB) with a cluster role | The Workflow that exists |
| Traffic out | The Bash toolset is on by default, and its allowlist is no egress control by its own documentation. Telemetry is on by default. Both can be turned off | No shell and no web tool in the code of the run |
| Limits, spend record, masker | A second set to set up and to watch | The ones of the task job |
| Due check, one comment, private repositories only, second run of each query | Not there: to build around it | Built here |

The issue asks for this comparison on the same replayed alerts. That part is not done: the replay needs the cluster. From the documentation, the extension needs less to run and has fewer ways out for data, and each part of the last row must be built in both cases. When the replay misses the bar of 8 of 10, run HolmesGPT on the same 10 alerts before more work on this agent.

Cost to build, as an estimate: 400,000 tokens and one day. It deletes no internal code.
