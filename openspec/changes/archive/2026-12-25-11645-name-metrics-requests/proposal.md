# Proposal: #11645

## Why
The GitHub requests of `devops roadmap metrics` count as `repo="other"` and `row="other"` (#11645). The Grafana Explore queries of `docs/CLUSTER.md` select `job="roadmap-service"`, which sends no request now, because each row runs in a pod of its own. So nobody can read what the metrics row costs, or what spent the budget.

## What Changes
- `devops roadmap metrics` collects the metrics of each repository in `request_scope(repo=<repository>, row="metrics")`.
- The queries of `docs/CLUSTER.md` and `k8s/README.md` for `devops_cli_github_requests_total` select `job=~"roadmap-.+"` or the row. They use the form of the alert rules for a series that starts in the window.

The change fits one pull request.

## Capabilities
- `github-api-metrics`: the requirement of the labels `repo` and `row` has a scenario for the metrics command. The commands that enter a scope are 19 of 33, and `docs/CLUSTER.md` names the metrics command no more as one whose requests count as `other`.

## Impact
The label `repo` gets the repositories of `service.repos`, and `row` gets `metrics`. Both label sets stay bounded. No alert rule and no dashboard selects `row="other"`. The scope also selects the installation of the GitHub App by the owner of the repository, as for the other row pods (#11663): a repository whose owner has no entry in `service.github_app.installation_ids` fails with a configuration error, and the command collects the others.

## Feasibility
Queries on the cluster on 2026-12-25:

- `count by (job, repo, row) (last_over_time(devops_cli_github_requests_total[12h]))` gives 194 series for `roadmap-metrics`, all with `repo="other"` and `row="other"`, and none for `roadmap-service`.
- Each changed query for `job=~"roadmap-.+"` gives a result. The two queries for `row="metrics"` give none until a release holds this change.

## Existing Tool Considered
`request_scope` of `src/devops_cli/github/request_scope.py` sets the labels already. The change adds one use of it and deletes no code.
