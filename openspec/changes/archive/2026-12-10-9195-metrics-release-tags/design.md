# Design

## Decisions

- One pass over `HEAD` with `--reverse`: a commit that carries a `v*` tag closes the group. A commit with two tags gives the issues to the tag that `get_git_tag_entries` lists first (made first), as the walk over the ranges did.
- The functions take the tag list as an optional argument, so a report lists the tags once and a direct call still works with no argument.
- The release reads keep their failure rule: a `git log` that fails gives no release.
- The interval is 20 minutes, not longer, because of the 30-minute window of `RoadmapServiceItemStuck`.

## Rejected alternatives

- `git tag --contains` for each issue commit: one process for each commit.
- A cache of the counts for each tag in memory: tags never change, but the process restarts and the cadence read still lists them all.
