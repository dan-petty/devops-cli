# Design

## Decisions

- **The title holds the last day of the period.** The agent knows no date. The title is also different for each week, so an item is easy to find.
- **The review tasks read this repository only.** The items are public, and `service.repos` can hold a private repository.
- **A task proposes at most one new issue, and the monthly task none.** A task that comes back must not fill the backlog.

## Rejected alternatives

- **A CronWorkflow of Argo that files the items.** It needs a new command and a GitHub token in one more pod. GitHub Actions has both.
- **Open the same item again.** The comments of all periods then go into the input of each run, and the item is never done.
