# Design

## Decisions

- Change only the cron expression. The step rebuilds its 14 daily snapshots from Loki at each run, so no state needs a guard against a double count.

## Rejected alternatives

- Store one snapshot for each day and skip a run that finds one. The step already rebuilds the snapshots from Loki, so a store adds state and code for no gain.
