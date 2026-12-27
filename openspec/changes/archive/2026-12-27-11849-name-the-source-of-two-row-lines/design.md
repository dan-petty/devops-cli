# Design

## Decisions

### Remove the lines, do not export them

| Line | In a log of the Service | With `log_job_line` in a sweep |
| :--- | :--- | :--- |
| Queue and interval | 2,894 lines on one day | The same number, for two values that the gauges hold |
| `stage left out` | 34 lines a day | Each left-out item in each of about 900 stage rounds a day |

The line `stage left out` was written once, and again only when the kind changed. This rule was in the memory of one process. Each sweep is a new process, so the rule needs a record in the store. The metric and the command give the same reason with no record.

### No process shows the lines

- The Service process, whose level is `INFO`, runs the router. It starts a sweep and runs no row.
- `devops roadmap run`, `sweep` and `stage` keep the level `WARNING` for these loggers.

### The kind stays, the text goes

`skipped_reasons` gave the kind and the text of each reason, and only the line read the text. It is `skipped_kinds` now and gives the kind, which is the label `reason`. `devops roadmap explain` reads the text from the selection.

## Risks

- A person who wants the reasons of all items of a repository reads the metric by `reason`, and then `explain` for each item.
