# Proposal: give item releases the commits each tag reaches

## Why
Issue #9290. PR #9287 (#9195) read the history of the tags in one `git log --reverse` pass and gave the closing references to the next commit that carries a `v*` tag. Log order is by commit date, not by reachability. The review of the draft found two wrong results that the merge kept: a commit of a side branch that a merge brings in after a tag goes to the earlier tag, and a tag on a branch that `HEAD` does not reach gets no issue. The old walk gave each tag the range between it and the tag before it.

## What Changes
- `get_item_releases` reads the commits that every `v*` tag reaches, with their parents, in one `git log --tags=v*`.
- The tags, in the order of their creation, each take the commits that they reach and no earlier tag reached. The closing references of those commits belong to the tag.
- The spec `project-metrics-dashboard` has a scenario for a branch that a merge brings in after a tag.
- The documents name the setting `roadmap.metrics.interval_minutes` in place of a fixed 15 minutes.

## Capabilities
- Modified: `project-metrics-dashboard`.

## Impact
On this repository (756 tags) the old walk and the new pass give the same release for all 2,811 issues, in 49 s and 1.7 s. The call count stays at one `git log`.

## Feasibility
The review reproduced both cases in scratch repositories, and the new pass matches the old walk on both.

## Existing Tool Considered
`git log --tags` with the parents of each commit gives the graph in one read. `--first-parent` drops the commits of a merged branch. `--topo-order` fixes the order of parents and children but does not say which tag holds a commit.
