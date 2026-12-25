# Design

## Context

Each run of the step reads 14 daily checks. Each check counts the attempts of 7 days, so one missed first pass stays in the checks of 7 days. The step keeps no state between two runs: the open issue and its marker are its only memory. See `proposal.md` for the two defects.

## Goals / Non-Goals

**Goals:**

- Each grade issue has one defined end, and the step does not file it again for the same reason.
- The efficiency signal compares equal measures.
- A person sees from one log line that a run has no baseline.

**Non-Goals:**

- The trigger for a drop, and a second issue for the same efficiency rise after a close.
- The mode `on` (#8866).

## Decisions

### The close time of the issue marks the grade-100 period

`_index_closed_measure_checks` gives the newest `closed_at` of the grade-100 issues of each workflow key. The step files a new grade-100 issue only when the workflow left grade `100` in a daily check after that time. Two facts show this:

- a daily check after the close misses a first pass;
- the check before the newest one holds another grade. This is the return from `too few`, where no attempt missed a first pass.

A run on the day of the return files the issue. The daily checks before the entry are no proof: when the entry days leave the 14 checks, each workflow that holds `100` seems to enter late.

### `too few` closes the issue

The step posts one comment that names the grade and closes the issue as completed. In this project, `not planned` keeps an issue off the roadmap (`docs/roadmap/intake.md`), and a later drop must be able to file a new issue.

### The recorded medians are the only input of the efficiency signal

`HistoryBaseline.efficiency_exceeded` takes no argument. In cold start it compares `tokens_median_7d` with `tokens_median_28d`, and the same for the seconds and the cost. The issue body gives the two medians and the mean.

### A failed Prometheus request fails the run

`read_prometheus_baselines` raises `ServiceRequestError`, and the run writes `result=failed`, as for a failed Loki request. A run that goes on without the baseline would close an open efficiency issue, because the signal is absent.

## Rejected alternatives

- **A start date of the period in the issue marker.** GitHub already gives `closed_at` in the search that the step sends (`IssueSearchHit` in `src/devops_cli/github/client.py`).
- **A create only on the day when the workflow enters grade `100`.** The two workflows that hold `100` now would get no issue when the mode becomes `on`.
- **Data for `stable_100_days`.** No recorded series gives the changes of a first-pass rule, and a person or agent closes the issue after the check.
- **`prometheus.url` in ConfigMap `devops-cli-config`.** Each workload of the namespace reads it, and most of them may not reach Prometheus. `k8s/devops/workflowtemplate-project-review.yaml` sets the variable in the same way.

## Risks / Trade-offs

- A workflow with few attempts can move between `too few` and `100`. It gets one new issue for each return to `100`.
