# Design

## Decisions

- The pass keeps the commits and their parents in memory and walks from each tag with a set of the commits that earlier tags reached. Each commit is visited once, so the walk costs the size of the history.
- A tag with two tags on one commit: the tag made first takes the commit.
- A failed `git log` releases no issue, as before.

## Rejected alternatives

- `git log --reverse` with the issues since the last tagged commit: log order is by date, not by reachability.
- `--first-parent`: it drops the commits of a merged branch, which the range walk counted.
