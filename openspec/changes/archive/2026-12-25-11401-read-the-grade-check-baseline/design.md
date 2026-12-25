# Design

## Context

The recording rules of #5174 give the 7-day and the 28-day median of tokens, seconds and cost for each success. The step and `devops roadmap eval grades` read them through `read_prometheus_baselines`. See `proposal.md` for the defects.

## Goals / Non-Goals

**Goals:**

- The efficiency signal compares equal measures.
- A person sees from one log line that a run has no baseline.

**Non-Goals:**

- New recording rules, and the limit of 25%.

## Decisions

### The recorded medians are the only input of the efficiency signal

`HistoryBaseline.efficiency_exceeded` takes no argument. In cold start it compares `tokens_median_7d` with `tokens_median_28d`, and the same for the seconds and the cost. The issue body gives the two medians and the mean.

### The line for a missing baseline goes through the logger of the result lines

`log_job_line` writes the warning to stderr of the pod, so Loki holds it. The `INFO` lines of the logger of the step do not reach Loki: 9 days of logs hold no line `grade-check planned`.

### A failed Prometheus request fails the run

`read_prometheus_baselines` raises `ServiceRequestError`, and the run writes `result=failed`, as for a failed Loki request. A run that goes on without the answer could close an open efficiency issue, because the signal is absent.

## Rejected alternatives

- **`prometheus.url` in ConfigMap `devops-cli-config`.** Each workload of the namespace reads it, and most of them may not reach Prometheus. `k8s/devops/workflowtemplate-project-review.yaml` sets the variable in the same way.
- **No efficiency signal in cold start.** Both medians exist before the baseline is ready.

## Risks / Trade-offs

- An outage of Prometheus at the time of a run ends the run. The next run comes 6 hours later.
