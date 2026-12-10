# Proposal: walk only the kept release tags in the metrics row

## Why
Issue #9195. The metrics row started 3 git processes for each `v*` tag in each round, and kept only the newest 10 releases. For the 747 tags of devops-cli that is about 2,200 processes, in 9 repositories, every 13 minutes. In the metrics lanes, 9,458 of 15,871 git spans of the Service in 1 hour (60%) had that shape, about 8.4k s of git time a day. The row feeds panels of 24 hours and 7 days, so the 13-minute cadence costs more than they need.

## What Changes
- `get_release_cadence_metrics` reads git only for the newest `limit` tags. The tag before them gives its name and date.
- `get_item_releases` reads the history with one `git log --reverse --decorate-refs=refs/tags/v*`. The closing references collect until a commit that carries a `v*` tag, and the tag gets them. A tag that the history does not carry releases no issue.
- `collect_project_metrics_report` lists the tags once and gives the list to both functions.
- `k8s/devops/configmap.yaml` sets `roadmap.metrics.interval_minutes: 20`, with the reason.
- The spec `project-metrics-dashboard` says so.

## Capabilities
- Modified: `project-metrics-dashboard`.

## Impact
At most 2 × `limit` + 1 git calls for the cadence and 1 for the item releases, in place of about 3 for each tag. On this repository 756 tags: the old walk took 33 s, the new pass 0.9 s, and both gave the same release for 2,809 of 2,811 issues (the other 2 belong to a tag newer than the checkout). 1 day after the deploy: `devops_cli_service_jobs_total{row="metrics"}` below 650, `subprocess.git` calls below 200,000, and metrics GitHub requests below 6,500.

## Feasibility
- `get_release_cadence_metrics` called `extract_commits_and_prs` for every tag and cut to `limit` at the end, and `get_item_releases` ran one `git log` for each tag (`src/devops_cli/github/metrics.py`).
- `RoadmapServiceItemStuck` reads `last_over_time(devops_cli_roadmap_stalled_items[30m])` (`k8s/devops/monitoring/prometheus-rules-values.yaml`), so the interval stays at 20 minutes or less.

## Existing Tool Considered
`git log --decorate-refs` gives the tags of each commit in one read, so no library is necessary. `git tag --contains` and `git describe --contains` work on one commit at a time. GitPython and pygit2 add a dependency for one log read. The setting `roadmap.metrics.interval_minutes` exists, so the cadence change needs no code.
