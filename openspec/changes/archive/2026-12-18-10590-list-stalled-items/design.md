# Design

## Decisions
- One function, `stalled_items`, in `src/devops_cli/github/metrics.py` holds the check. `get_item_age_metrics` and the inbox call the same per-item predicate (`_is_stalled_item`), so the list and the metric agree by construction.
- The class `stalled` is last among the classes of the jobs and is a job class (an agent clears it). Its line names the phase, the age, and the reason it is not parked: the item matches the stage filter, the implement filter, or both. The line clears with `devops roadmap explain <number>`.
- The command reads the stalled lines only for `--kind stalled`. A plain inbox run does not read label events, so its request budget stays as `devops roadmap inbox --dry-run` prints it. With `--kind stalled`, the dry run adds the reads of the label events.

## Rejected alternatives
- A new command `devops roadmap stalled`: `devops roadmap inbox` has the class filter `--kind` (`src/devops_cli/commands/roadmap_items.py:138`) and the alert already names the inbox, so a new command adds a second place to learn.
- A flag on `devops roadmap explain`: it takes one issue number (`Arguments: item`), so it cannot list a set.
- Add the label values `item` to the metric: a series for each item breaks the cap on series of the gauge set in `inbox_kind.py`.
