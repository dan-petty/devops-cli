# Proposal: #11281

## Why
The incident step files the issue of each cluster alert in the first repository of `service.repos`. When that repository is public and the cluster is private, the public issue list holds the alarms and the live state of the cluster.

## What Changes
- The new setting `roadmap.incident.issue_repo` (`owner/name`) names the repository of the issues of cluster alerts. Unset, nothing changes.
- The step stops with an error when `service.repos` does not hold that repository.
- An alert with an open issue in the first repository keeps that issue. The step opens no second one, and still closes it when the alert is quiet.
- An open pull request of each of the two repositories keeps an alert issue open when it closes that issue.

## Capabilities
- `incident-issue-repository`: new.
- `roadmap-incident`: the requirement about the one repository of the cluster triggers.

## Impact
This change sets no value. The environment sets the value in ConfigMap `devops-cli-config-overrides`, next to `service.repos`. With the setting, a run with signals adds one GitHub search. The JSON line of the step names an issue of the other repository as `owner/name#<number>`.

## Feasibility
- `incident_repository` in `src/devops_cli/roadmap/steps/incident.py` returned `service.repos[0]`, and no setting changed it.
- `roadmap.incident.env_tree_repo` feeds the timeline only.
- The token of the step is for the installation of the owner, and the step already reads the environment tree repository with it.
- On 2026-12-24 a GitHub search for `owner/name#<number>` in one repository found the items that name that issue, and none for an unknown number.

## Existing Tool Considered
Alertmanager has no receiver that opens a GitHub issue. `m-lab/alertmanager-github-receiver` opens issues from a webhook, but it would replace the triggers, the event counts and the 24-hour close of this step. A setting of the present step costs about 100 lines.
