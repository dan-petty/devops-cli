# Design

## Context

The inventory compares the text of each `logger.info` call in `src/devops_cli` with `docs/`, `k8s/` and the skills. It keeps the lines that a row of `devops roadmap sweep` or `devops roadmap metrics` can reach and that a text tells a person to read.

| Line | Named by | Decision |
| :--- | :--- | :--- |
| `The alternatives check of <repo> is off: <reason>` (`alternatives_submit.py`) | `docs/CLUSTER.md`, alert `RoadmapServiceAlternativesNotSearching` | Use `log_job_line` |
| `The row open of <repo> would open the pull request of #<n> …` (`open_row.py`) | `docs/CLUSTER.md`, row `open`, and `docs/CONFIGURATION.md`, `roadmap.open.mode` | Use `log_job_line`: the line is the one output of the mode `plan` |
| `Implement Job <job> left #<n> of <repo> out …` (`implement/implement_submit.py`) | `docs/CLUSTER.md`, row `implement` ("logs one line") | Use `log_job_line` |
| `The row <row> of <repo> has <n> items in its queue …` (`run.py`) | `docs/CLUSTER.md`, row intervals | No change: 2,894 lines on one day, and the sweep sends both values as `devops_cli_roadmap_row_queue_items` and `devops_cli_roadmap_row_interval_seconds` |
| `stage left out: repo=… item=… reason=…` (`stage/stage_left_out.py`) | `docs/CLUSTER.md`, row `stage` | No change: the rule "once, and again only when the kind changes" is in the memory of one process, so each sweep would write each left-out item again. `devops roadmap explain` gives the reason of an item |

A separate issue text holds the last two lines, because their sentences in `docs/CLUSTER.md` need a decision.

These lines are not in the list, because a log holds them:

- `stage item failed`, `implement attempt`, the reference step lines, the decision lines and the result lines are on the loggers of `_LINE_LOGGERS`.
- The lines on a suspended row, a failed row, a wait for a window and a deleted Job are warnings, and the OpenTelemetry handler exports them.
- The research purge and the job probe run in the Service process, which has the level `INFO`.

`devops roadmap metrics` reaches no `INFO` line that a text names.

## Decisions

### `log_job_line`, not a lower level

A lower level for all loggers would export each `INFO` line of about 200 pods an hour. `log_job_line` moves only the lines that a person must find. It also redacts the text.

### `INFO`, not `WARNING`

A check that is off, a mode `plan` and a Job that left its item out are correct states. The alert is the signal for a person, and the line gives the reason.

### The alert row reads the dashboard with all jobs

In the 2 days before 2026-12-27, Prometheus has the two gauges of the check only from the job `roadmap-sweep`, and the count of the searches only from the job `roadmap-alternatives`. The value `roadmap-service`, which the row named, shows no data.

## Volume

| Line | Volume |
| :--- | :--- |
| The check is off | 6 a day for each repository, because the row is due each 239 minutes. Nine repositories give at most 54 |
| The row `open` in the mode `plan` | One for each waiting branch in each round. A week of the Service had 0. A branch that waits for one day can give about 200, because the row is due each 7 minutes while a branch waits |
| A Job that left its item out | One for each such Job. A week of the Service had 0 |

The rounds come from Prometheus and the lines from Loki, both read on 2026-12-27.

## Risks

- A branch that waits for days in the mode `plan` repeats its line. The line ends when a person opens the pull request or sets the mode. No present helper holds a line back across sweep pods, and this change adds no state for it.
