# Design

## Decisions
- **Share of the limit.** The share of a repository is `ceil(remaining / repositories left)`. With a limit of 5 and 9 repositories, the first 5 repositories take 1 item each. With 2 repositories, the first takes 3 and the second takes 2. A repository with fewer items than its share leaves the rest for the repositories after it.
- **Rotation from the clock.** The start is `floor(time / 4 hours) mod repositories`. The schedule runs once for each period, so the start moves one place for each run, for any number of repositories. A stored cursor needs a store that a plan run does not write (the spec of `--plan` allows no job record), and a second run in the same period would read the same order.
- **Repeat in a plan run.** A plan run writes no mark, so an item whose inputs did not change goes to the model again when a later run reaches it. The spec says this. With the rotation, a repository comes first once for each `n` runs, so the repeat of the same 5 items in each run ends. The input hash of the mode `on` stops the repeat in a live run.

## Rejected alternatives
- Raise `roadmap.resolve.limit`: more model calls in each run, and the starving stays for a larger number of repositories.
- Keep the hash of a planned item in Valkey: a new store for a measuring run, and it does not reach the second repository while the first one holds 5 or more unplanned items.
