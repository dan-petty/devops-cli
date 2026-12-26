# Proposal: #11697

## Why
A new P2 or P3 item can wait up to 4 hours for its first alternatives check (#11697). The row `alternatives` takes its interval from the queue that its last round recorded. A round that finds each item checked records 0, and the next round is then due after 239 minutes. An item that comes in this time does not change the record. Refine waits for the check, so no plan and no pull request can start.

## What Changes
- Before a round judges whether the row is due, it counts the open items that the check can take and that hold no check. When this count is above the recorded queue, the row uses it for its interval.
- The count reads the listing of open items that the round reads for the urgent wakes. It sends no request of its own.

The change fits one pull request.

## Capabilities
- `roadmap-alternatives/selection`: a round counts the unchecked items before it judges the row.
- `roadmap-row-cadence`: the backlog rule of `alternatives` also uses that count.

## Impact
In the cluster, the row is due for a new item of each priority 20 minutes after its last round, and the next sweep starts the check. The sweeps come about 5 minutes apart, and at high load the time between two rounds can be longer. Each item gets the same first check, only earlier. A new P0 or P1 item also counts, so the row can take it before its Priority is 10 minutes old. As after each backlog round today, one more round follows 20 minutes later. It can recheck up to 5 items whose check is due, so the rechecks of old items also come sooner while new items arrive.

## Feasibility
Read on the cluster on 2026-12-26:

- `queues.json` is on the volume of the sweep pods, so the record of one round reaches the next pod.
- `devops_cli_roadmap_row_interval_seconds{row="alternatives"}` for `dan-petty/devops-cli` gave 1200 s in each round until 23:20 UTC on 2026-12-25 and 14340 s after the round of 23:34 UTC. #11679, #11685 and #11686 came after that round and had no check 2 hours later.
- `devops_cli_roadmap_row_queue_items{row="alternatives"}` exists for 8 repositories. It does not exist for `dan-petty/homelab`, which is private: the check is off there, so its rounds record no queue.

## Existing Tool Considered
The key `urgent_placed` (#11199) wakes the row for a new P0 or P1 item. It reads the label events of each candidate and starts the fast lane, which takes only P0 and P1 items. The backlog rule (#5470) already holds the wanted interval, so the change gives that rule a current count and adds no new wake.
