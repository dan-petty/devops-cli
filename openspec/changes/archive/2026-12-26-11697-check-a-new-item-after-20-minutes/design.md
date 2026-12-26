# Design

## Decisions
- `takeable_unchecked` in `src/devops_cli/roadmap/alternatives.py` uses the same three predicates as `select_items`: `_is_eligible`, no check time, and not in the retry delay. The count is thus the queue that a round started now records.
- `_Cadences.with_unchecked` in `src/devops_cli/roadmap/run.py` replaces the queue of the row for this round only. `queues.json` keeps the queue of the last round.
- The row uses the larger of the two numbers. A round after a backlog round then comes 20 minutes later, as before this change, and it can recheck old items.
- `run_due_jobs` reads `store.open_items()` through one cached function, which the urgent wakes and the count share.
- A row with no recorded queue keeps its interval. A round that finds the check off records no queue, so a private repository gets no more rounds, and the count needs no read of the visibility of the repository.

## Rejected alternatives
- A wake key for a P2 or P3 item, as `urgent_placed` is for P0 and P1. It needs a read of the label events of each candidate, and the backlog interval already bounds the wait.
- A record of the count in `queues.json` at each round. Each sweep would write the file, and the gauge of the queue would no longer show what the last round of the row counted.
- A shorter `interval_minutes`. Each round reads the listing and rechecks up to 5 items, so the rechecks would come more often with no new item.
- A read of `web_search_of` before the count. It costs one request for each round of each repository.

## Limits
- A repository whose check goes off after a round recorded a queue keeps that record. With an unchecked item, its row is then due every 20 minutes. Such a round logs that the check is off and starts no Workflow. A recorded queue above 0 had this effect before.
- The gauge `devops_cli_roadmap_row_interval_seconds` still shows the interval that the last round of the row computed.
