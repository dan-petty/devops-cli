# Design

## Context

See `proposal.md` - Why. `k8s/devops/monitoring/prometheus-rules-values.yaml` holds four selectors that ask for `job="roadmap-service"` on series that a row pod sends:

| Rule | Line | Series | Job of today |
| --- | --- | --- | --- |
| gauge side of `RoadmapServiceAlternativesNotSearching` | `:530` | `devops_cli_roadmap_alternatives_unchecked_items` | `roadmap-sweep` |
| `RoadmapServiceItemStuck` | `:553` | `devops_cli_roadmap_stalled_items` | `roadmap-metrics` |
| `RoadmapIssueTwoBranches` | `:563` | `devops_cli_roadmap_issue_branches` | `roadmap-sweep` |
| `PageTextFetchesFailing` | `:659-671` | `devops_cli_page_text_fetches_total` | `roadmap-alternatives`, `roadmap-refine`, `roadmap-task` |

The job of a pod is the name of its Workflow (`docs/CLUSTER.md:55`). The Workflows `roadmap-sweep` and `roadmap-metrics` start a pod on a schedule (`k8s/devops/cronworkflow-roadmap-sweep.yaml:16`, `k8s/devops/cronworkflow-roadmap-metrics.yaml:15`), and the pods of `roadmap-alternatives`, `roadmap-refine` and `roadmap-task` fetch the page text. Each start is a new pod with its own `instance`, and Prometheus keeps the last value of an ended pod in the window.

The file already holds the newest-pod pattern from #11126 (closed, completed) for 3 gauges and 1 record: `k8s/devops/monitoring/prometheus-rules-values.yaml:44-53`, `:147-156` and `:412-421`. Its shape is `last_over_time(x[W]) and (max_over_time(timestamp(x)[W:s]) == on (...) group_left () max by (...) (max_over_time(timestamp(x)[W:s])))`.

## Goals / Non-Goals

**Goals:**

- Each of the four rules reads the series of the pod that sends it.
- The three gauge rules give the values of the newest pod of each repository, not the maximum over the pods, at each evaluation.
- The promtool cases send each series with the job of its pod, and one case of each gauge shows that an ended pod does not fire an alert or hold one.
- The living spec and `docs/CLUSTER.md` name the present jobs.

**Non-Goals:**

- Change a threshold, a wait or a severity of the four rules, or the counter side of `RoadmapServiceAlternativesNotSearching` (`job=~"roadmap-service|roadmap-.+"`).
- Fix the `devops_cli_github_requests_total{job="roadmap-service", row="metrics"}` queries of `docs/CLUSTER.md:55` (see Open Questions).
- Change a dashboard panel.
- Change the three rules and the record of #11126. Their subquery step is 1 minute, so they read a new sample at most one evaluation late.
- Change the writer of a series, an instrument, or `src/`.

## Decisions

### D1: Select the job of the pod that sends each series

Change the four selectors to the jobs of the table above:

- `devops_cli_roadmap_stalled_items{job="roadmap-metrics"}` in `:553`.
- `devops_cli_roadmap_issue_branches{job="roadmap-sweep"}` in `:563`.
- `devops_cli_roadmap_alternatives_unchecked_items{job="roadmap-sweep"}` in `:530`.
- `devops_cli_page_text_fetches_total{job=~"roadmap-.+"}` in `:659-671`, on each of the 9 matchers of the expression. The series is a counter, so an ended pod adds nothing to an hour in which it sent nothing, and the matcher needs no list of the Jobs. The rules on web searches use the same form (#11408). A list of names is wrong as soon as another Job fetches pages: `roadmap-task` did so on the day of this plan.

The evidence is the cluster query of the issue (2026-12-25 01:13 UTC), which lists `roadmap-metrics` 2,387 series of the stalled items, `roadmap-sweep` 5,885 of the issue branches and 78 of the unchecked items, and `roadmap-alternatives` 14 and `roadmap-refine` 2 of the page fetches, with no row of `roadmap-service`. The writer of each series matches it: `src/devops_cli/github/metrics.py:1558` (`emit` of the stalled items), `src/devops_cli/roadmap/steps/cleanup.py:150` (issue branches), `src/devops_cli/roadmap/alternatives.py:2304` (unchecked items), and `src/devops_cli/ai/page_text.py:122-128` (page fetches, counted by the process that fetches).

`job="roadmap-service"` stays in no selector of those four series, so `prometheus-rules-values.yaml` selects the Service's job for 7 metrics only: the 5 `devops_cli_service_*` and page metrics that the Service pod sends or serves, `scrape_samples_scraped` and `up` (census in the proposal).

### D2: Read the newest pod of the repository for the three gauges

Add the newest-pod join of #11126 to the three gauge rules, with the window of the rule: 30 minutes for `RoadmapServiceItemStuck` and `RoadmapIssueTwoBranches`, and 7 days for the gauge side of `RoadmapServiceAlternativesNotSearching`. Each rule keeps its window, so the alternatives alert holds while the row is suspended, and the other two report the count of the last metrics or sweep round. The shape of a rule on the series `x` with the window `W` is:

```promql
max by (<labels of the alert>) (
  last_over_time(x[W])
  and (
    (timestamp(x) or max_over_time(timestamp(x)[W:5m]))
    == on (repo) group_left ()
    max by (repo) (timestamp(x) or max_over_time(timestamp(x)[W:5m]))
  )
)
```

**The join key is `repo`.** A pod sends all samples of a repository at one time (proposal, Feasibility), so one time names the newest pod. A key of `repo, phase` or `repo, issue` is wrong here: the newest pod sends no series for a phase or an issue that has nothing to count, so the last pod that had one stays the newest of that key, and its value holds the alert until it leaves the window. `RoadmapServiceWebhookDeliveriesFailed` has the key `repo` for the same reason.

**The time of the newest sample is exact.** The lookback of an instant selector is 5 minutes, and the steps of a subquery are at multiples of the step, not at the evaluation. So `max_over_time(timestamp(x)[W:5m])` finds each sample with a step in the 5 minutes after it, and misses a sample that is younger than the last step. An evaluation at 10:03 has its last step at 10:00 and does not read a sample of 10:01, so the value of an ended pod holds the alert until 10:05. `timestamp(x)` at the evaluation gives the newest sample of the last 5 minutes, which is that sample. `or` takes it when it exists, and takes the subquery for a series that is older. No sample is outside the two parts.

A smaller step makes the gap smaller and does not close it, and `[7d:1m]` has 10,080 steps against 2,016. A step larger than 5 minutes misses samples: a series with one sample at an off-grid minute gives a time with `[2h:5m]` and no series with `[2h:1h]`.

Each expression selects and groups by no `pod` and no `instance`.

### D3: Correct the text that the alert emits and the runbook that describes it

The summary, the description and the log step of `PageTextFetchesFailing` (`:677-678`) name the page fetches of the Service and `deployment/roadmap-service`. The selector of D1 makes the alert count the fetches of the roadmap Jobs, so the text names those Jobs, and the fixtures of the group hold the new text. Argo deletes the pod of a Workflow that succeeded (`podGC` of `k8s/devops/workflowtemplate-roadmap-refine.yaml:56`), so the log step reads Loki: `{service_name=~"roadmap-.+"} | log_logger="devops_cli.ai.page_text"`. The bridge of the logs gives each record the attribute `log.logger` (`src/devops_cli/telemetry/logging_bridge.py:117`).

`docs/CLUSTER.md` names the wrong job in 3 places:

- `:179`, the alert row of `RoadmapServiceAlternativesNotSearching`: "The rule counts the job `roadmap-service` and each `roadmap-` Job" and "The gauge ... is read over 7 days". The counter side keeps the sentence; the gauge becomes the series of the sweep pod, read as the newest sweep pod of the repository in 7 days.
- `:254`, the browser paragraph: "The rules read the counter `devops_cli_page_text_fetches_total` of the Service (`job="roadmap-service"`)". It becomes the counter of each roadmap Job that fetches pages.
- `:258`, the alert row of `PageTextFetchesFailing`: "page fetches of the Service" and the log step of `deployment/roadmap-service` become the page fetches of the roadmap Jobs and the Loki query.

The row of `PageTextFetchesFailing` in `k8s/README.md:388` names the page fetches of the Service too and gets the same correction.

The alert row of `RoadmapServiceItemStuck` (`:185`) and of `RoadmapIssueTwoBranches` (`:186`) name no job and keep their text.

### D4: Correct the requirement on the rules of the web searches

`openspec/specs/roadmap-stage/job/spec.md:228` requires `job=~"roadmap-service|roadmap-stage"` on the rules on web searches, while `RoadmapServiceWebSearchRefused` and the counter side of `RoadmapServiceAlternativesNotSearching` use `job=~"roadmap-service|roadmap-.+"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:510,512,533-535`). Pull request #11408 (merged) moved them and left the requirement as it was. Change the sentence to `job=~"roadmap-service|roadmap-.+"` and keep the sentence for the rules on model requests, GitHub writes and throttles, which use `job=~"roadmap-service|roadmap-stage"` today (`:106`, `:325`, `:462`).

### D5: Send each fixture series with the job of its pod

The fixtures of the four series send `job="roadmap-service"` today. Replace the label with the job of the pod that sends the series, so the firing cases fail on the rules of today. Each of the three gauges gets a quiet case with `job="roadmap-service"`. The matcher `job=~"roadmap-.+"` of the page fetches also matches that job, which sends none, so its quiet case stays `job="devops-cli"`. The web-search series of `roadmap_service_activity_hourly_tests.yaml` keep the jobs that #11408 gave them.

The cases of the newest pod:

- Two ended metrics pods with 28 and 12 stalled items and a new pod with 4: the last samples of the ended pods are in the 30 minutes before the evaluation, and the alert gives 4.
- An ended metrics pod with 3 items of phase `judged`, and a new pod at 91m that sends only phase `ready`: the alert fires at 90m and not at 91m.
- An ended sweep pod with 2 branches of issue 5026 and 3 of issue 5027, and a new pod at 91m that sends 2 branches of issue 5027 only: at 91m the alert gives issue 5027 with 2 and not issue 5026.
- Two ended sweep pods with 9 and 7 unchecked items and a new pod with 2, and an ended pod with 5 and a new pod with 0, in the hourly file: the alert gives 2, and it stays quiet.
- An ended sweep pod with 9 unchecked items and a new pod with 0 at 91m, in the file with an evaluation each minute: the alert fires at 90m and not at 91m.

The three cases at 91m evaluate the rule between two steps of the subquery, and each fails when the rule has no `timestamp(x) or`.

## Rejected alternatives

- **Widen the matcher alone and keep `max by (repo, ...)` of `last_over_time`.** The probe of D2 gives 9 from an ended pod where the newest pod gives 2. The gauge of the alternatives check is read over 7 days and the sweep CronWorkflow starts a pod every 5 minutes (`k8s/devops/cronworkflow-roadmap-sweep.yaml:16`), so the window of 7 days holds the last value of hundreds of ended pods, and any of them can fire or hold the alert.
- **Shorten the window to about one run instead of the timestamp join.** The alternatives row runs `roadmap.alternatives.interval_minutes` apart, 239 minutes by default and 20 minutes in the backlog case (`docs/CLUSTER.md:57`), and the alert exists because the row stopped on 2026-10-30 while the value stayed (`k8s/devops/monitoring/prometheus-rules-values.yaml:525-527`). A window of one run drops the alert while the row is suspended and can still read an ended pod of that run.
- **Keep `job="roadmap-service"` beside the new job of a gauge.** The Service pod sends none of the three gauges (issue cluster query; `docs/CLUSTER.md:55`), so the matcher would keep a job label that matches nothing.
- **Name the Jobs of the page fetches, `job=~"roadmap-alternatives|roadmap-refine"`.** The list misses `roadmap-task` today and each later Job, which is the fault of this issue again.
- **Use the subquery step `[7d:1m]`.** It leaves a gap of up to 1 minute and takes 5 times the steps (D2).
- **Change the dashboard panel `roadmap-service-telemetry.json:2328` in this change.** The panel selects `job=~"$job"` from the dashboard variable and is not an alert.

## Risks / Trade-offs

- The 7-day subquery of `[7d:5m]` adds 2,016 steps for each series in the window, twice in the expression. The window held 245 series on 2026-12-25 and can hold about 600. On that day the query of the gauge side took about 0.2 s more than `vector(1)` through `devops prometheus query`, and the group is evaluated each minute. The check after the release reads `prometheus_rule_group_last_duration_seconds`.
- A pod that sent the samples of one repository in two exports would have two times, and the rule would read only the later part until the next pod. No pod of the 6 hours before the check did so (proposal, Feasibility).
- The alert `RoadmapServiceAlternativesNotSearching` now stays quiet when the last sweep pod of the repository reported 0 unchecked items, also when an older pod reported more. That is the intended state: the newest pod saw the items.

## Open Questions

- **`docs/CLUSTER.md:55` names `job="roadmap-service"` in two Grafana Explore queries on `devops_cli_github_requests_total` with `row="metrics"`.** The metrics row runs in a pod of `roadmap-metrics`, so those queries read the wrong job as well. The set of this issue is the four series of the table, so this change does not edit them. Recommend a follow-up item for the two queries, or folding them into the item that fixes the other job matchers of `devops_cli_github_requests_total`.
