# Proposal: #11887

## Why

The alert `RagIngestBehind` fires when the last success of a repository is older than 360 seconds. A pass starts every 3 minutes, one pass runs at a time, and it takes one repository after the other. The files of a merge take 3 to 10 minutes. So the alert fires in a normal pass, for the repository with the changed files and for each one after it. In 7 days, 229 of 2,682 gaps between two successes of one repository were longer than 360 seconds, and 4 were longer than 30 minutes. A person can do nothing about the first group.

## What Changes

- The first part of the rule fires after 1,800 seconds, ten schedule periods, and not after 360.
- The description of the alert and two places of `k8s/README.md` say 30 minutes.
- The lookback of one hour, the part `absent`, `for: 0m` and the severity stay.

## Capabilities

- Modified: `rag-ingest`, three requirements of the lag alert.

## Impact

- The incident tickets of this alert name a real fault and not a normal pass.
- A real fault shows 24 minutes later. A failed Workflow still fires `ArgoWorkflowFailed` at once.
- The alert with the label of a repository is visible from 30 minutes to about one hour after its last success, and before from 6 minutes. When no repository has a sample in the last hour, the alert with no label follows, as before. When one repository fails and the others do not, its alert ends after that hour, as before, and `ArgoWorkflowFailed` goes on for as long as passes fail.

## Feasibility

The numbers come from `devops_cli_rag_ingest_last_success_timestamp_seconds` of the live Prometheus, 7 days until 2026-12-27 08:00 UTC. On 2026-12-26 at 17:57 UTC nine repositories fired. The log shows one pass from 17:54 to 17:59:39 with `9 of 9 repositories indexed`. The success time of devops-cli, the first of the pass, was 17:59:01, and the other eight followed in 38 seconds.

## Existing Tool Considered

Prometheus evaluates the rule, and `promtool` tests it. There is nothing to build.
