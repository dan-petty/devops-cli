# Proposal: #11679

## Why

Issue #11679 reports that `RoadmapServiceGitHubWritesHigh` and `RoadmapServiceModelRequestsHigh` read only the jobs `roadmap-service` and `roadmap-stage`. Each row of the Service now runs in a pod that sends its counters as `job="roadmap-<row>"`. On 2026-12-25 the two jobs sent 9% of the GitHub writes and 31% of the model requests of 24 hours. A burst of writes from the sweep, such as an echo loop with another bot, fired no alert. #11416 corrected four other alerts with this fault and did not name these two.

## What Changes

- Both rules read `job=~"roadmap-.+"`. The series of a workstation (`job="devops-cli"`) stay out.
- The floor of the model request alert is 1,500 requests an hour in place of 352. The factor of 3 on the median of 7 days and the wait of 30 minutes stay.
- The limit of 600 writes an hour stays.
- The summaries and the descriptions name the roadmap jobs, because the count is not of the Service alone.
- `docs/CLUSTER.md` and `k8s/README.md` give the new counts, and their queries read all roadmap jobs.

The change fits one pull request with #11670, which edits the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the jobs that both alerts count, and the floor of the model request alert.
- `roadmap-stage/job`: the selector of the rules on model requests and GitHub writes.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`, two promtool case files, `docs/CLUSTER.md` and `k8s/README.md`.
- No code, no setting and no dependency.

## Feasibility

**Premise verdict:** holds

Queries on the cluster on 2026-12-26 at 02:30 UTC, in the form of each rule over 7 days, one value an hour for the median and one value each 10 minutes for the largest hour:

| Count in one hour | Median, two jobs | Largest, two jobs | Median, `roadmap-.+` | Largest, `roadmap-.+` |
| :--- | ---: | ---: | ---: | ---: |
| GitHub writes | 21 | 306 | 98 | 357 |
| Model requests | 95 | 311 | 171 | 1,191 |

- With all jobs, 3 times the median is 514 model requests, and 15 of 154 hours were above it. The floor must carry the limit.
- The model requests stayed above 920 an hour for no 30 minutes of the 7 days.
- The hourly budget of the cluster is 4,000 GitHub requests, so 600 writes in an hour are possible.
- The promtool case with 700 writes of two sweep pods and the case with a burst of the refine and implement pods fail on the rules before this change.

## Existing Tool Considered

Prometheus, `promtool test rules` and `pint` cover the need. The change edits two expressions and their cases, for less than an hour of agent time, and builds nothing.
