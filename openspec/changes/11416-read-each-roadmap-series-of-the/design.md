# Design

## Context

See `proposal.md` - Why. `k8s/devops/monitoring/prometheus-rules-values.yaml` holds four selectors that ask for `job="roadmap-service"` on series that a row pod sends:

| Rule | Line | Series | Job of today |
| --- | --- | --- | --- |
| gauge side of `RoadmapServiceAlternativesNotSearching` | `:530` | `devops_cli_roadmap_alternatives_unchecked_items` | `roadmap-sweep` |
| `RoadmapServiceItemStuck` | `:553` | `devops_cli_roadmap_stalled_items` | `roadmap-metrics` |
| `RoadmapIssueTwoBranches` | `:563` | `devops_cli_roadmap_issue_branches` | `roadmap-sweep` |
| `PageTextFetchesFailing` | `:659-671` | `devops_cli_page_text_fetches_total` | `roadmap-alternatives`, `roadmap-refine` |

The job of a pod is the name of its Workflow (`docs/CLUSTER.md:55`). The Workflows `roadmap-sweep` and `roadmap-metrics` start a pod on a schedule (`k8s/devops/cronworkflow-roadmap-sweep.yaml:16`, `k8s/devops/cronworkflow-roadmap-metrics.yaml:15`), and the pods of `roadmap-alternatives` and `roadmap-refine` fetch the page text. Each start is a new pod with its own `instance`, and Prometheus keeps the last value of an ended pod in the window.

The file already holds the newest-pod pattern from #11126 (closed, completed) for 3 gauges and 1 record: `k8s/devops/monitoring/prometheus-rules-values.yaml:44-53`, `:147-156` and `:412-421`. Its shape is `last_over_time(x[W]) and (max_over_time(timestamp(x)[W:s]) == on (...) group_left () max by (...) (max_over_time(timestamp(x)[W:s])))`.

## Goals / Non-Goals

**Goals:**

- Each of the four rules reads the series of the pod that sends it.
- The three gauge rules give the value of the newest pod of each label group, not the maximum over the pods.
- The promtool cases send each series with the job of its pod, and one case of each gauge shows that an ended pod does not fire an alert or hold one.
- The living spec and `docs/CLUSTER.md` name the present jobs.

**Non-Goals:**

- Change a threshold, a wait or a severity of the four rules, or the counter side of `RoadmapServiceAlternativesNotSearching` (`job=~"roadmap-service|roadmap-.+"`).
- Fix the `devops_cli_github_requests_total{job="roadmap-service", row="metrics"}` queries of `docs/CLUSTER.md:55` (see Open Questions).
- Change a dashboard panel or `k8s/README.md:388`.
- Change the writer of a series, an instrument, or `src/`.

## Decisions

### D1: Select the job of the pod that sends each series

Change the four selectors to the jobs of the table above:

- `devops_cli_roadmap_stalled_items{job="roadmap-metrics"}` in `:553`.
- `devops_cli_roadmap_issue_branches{job="roadmap-sweep"}` in `:563`.
- `devops_cli_roadmap_alternatives_unchecked_items{job="roadmap-sweep"}` in `:530`.
- `devops_cli_page_text_fetches_total{job=~"roadmap-alternatives|roadmap-refine"}` in `:659-671`, on each of the 9 matchers of the expression.

The evidence is the cluster query of the issue (2026-12-25 01:13 UTC), which lists `roadmap-metrics` 2,387 series of the stalled items, `roadmap-sweep` 5,885 of the issue branches and 78 of the unchecked items, and `roadmap-alternatives` 14 and `roadmap-refine` 2 of the page fetches, with no row of `roadmap-service`. The writer of each series matches it: `src/devops_cli/github/metrics.py:1558` (`emit` of the stalled items), `src/devops_cli/roadmap/steps/cleanup.py:150` (issue branches), `src/devops_cli/roadmap/alternatives.py:2304` (unchecked items), and `src/devops_cli/ai/page_text.py:70` (page fetches, counted by the process that fetches).

`job="roadmap-service"` stays in no selector of those four series, so `prometheus-rules-values.yaml` selects the Service's job for 7 metrics only: the 5 `devops_cli_service_*` and page metrics that the Service pod sends or serves, `scrape_samples_scraped` and `up` (census in the proposal).

### D2: Read the newest pod of each label group for the three gauges

Add the newest-pod join of #11126 to the three gauge rules, with the window of the rule:

- `RoadmapServiceItemStuck`: window 30m, join key `(repo, phase)`.
- `RoadmapIssueTwoBranches`: window 30m, join key `(repo, issue)`.
- the gauge side of `RoadmapServiceAlternativesNotSearching`: window 7d, join key `(repo)`.

Each rule keeps its own window, so the alert keeps the behavior that the issue records: the alternatives alert holds while the row is suspended, and the stalled and branch alerts report the count of the last metrics or sweep round.

The probe of the plan with `promtool` 3.17.0 (`.data/agent/scratch/probe/test.yaml` and `test5.yaml`, not committed) gives two facts of the shape:

- With `devops_cli_roadmap_alternatives_unchecked_items{job="roadmap-sweep"}` at 9 from `pod-old-1`, 7 from `pod-old-2` and 2 from `pod-new`, `max by (repo) (last_over_time(x[7d]))` gives 9, and `last_over_time(x[7d]) and (max_over_time(timestamp(x)[7d:5m]) == on (repo) group_left () max by (repo) (max_over_time(timestamp(x)[7d:5m])))` gives 2.
- A subquery step coarser than the 5-minute lookback of the instant selector misses a sample: a series with one sample at an off-grid minute gives `720` with `[2h:5m]` and no series with `[2h:1h]`.

The step of each subquery SHALL therefore be no larger than 5 minutes. The 30-minute windows take `[30m:1m]` (30 steps); the 7-day window takes `[7d:5m]`, 2,016 steps, which is the cheapest step that finds every sample. Keep the join key out of `by (...)` of the comparison as the existing pattern does, and keep `by (repo, ...)` of the outer aggregation so one value of a label group reaches the alert.

### D3: Correct the text that the alert emits and the runbook that describes it

The summary, the description and the log step of `PageTextFetchesFailing` (`:677-678`) name the page fetches of the Service and `deployment/roadmap-service`. The selector of D1 makes the alert count the fetches of the two Jobs, so the text names `roadmap-alternatives` and `roadmap-refine` and the logs of their pods instead, and the fixtures of the group hold the new text.

`docs/CLUSTER.md` names the wrong job in 3 places:

- `:179`, the alert row of `RoadmapServiceAlternativesNotSearching`: "The rule counts the job `roadmap-service` and each `roadmap-` Job" and "The gauge ... is read over 7 days". The counter side keeps the sentence; the gauge row becomes the series of the sweep pod, read as the newest sweep pod in 7 days.
- `:254`, the browser paragraph: "The rules read the counter `devops_cli_page_text_fetches_total` of the Service (`job="roadmap-service"`)". It becomes the counter of the Jobs `roadmap-alternatives` and `roadmap-refine`, and the paragraph gives the jobs of both selectors of the rule.
- `:258`, the alert row of `PageTextFetchesFailing`: "page fetches of the Service" and the log step of `deployment/roadmap-service` become the page fetches of those two Jobs and the logs of their pods.

The alert row of `RoadmapServiceItemStuck` (`:185`) and of `RoadmapIssueTwoBranches` (`:186`) name no job and keep their text.

### D4: Correct the requirement on the rules of the web searches

`openspec/specs/roadmap-stage/job/spec.md:228` requires `job=~"roadmap-service|roadmap-stage"` on the rules on web searches, while `RoadmapServiceWebSearchRefused` and the counter side of `RoadmapServiceAlternativesNotSearching` use `job=~"roadmap-service|roadmap-.+"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:510,512,533-535`). Pull request #11408 (merged) moved them and left the requirement as it was. Change the sentence to `job=~"roadmap-service|roadmap-.+"` and keep the sentence for the rules on model requests, GitHub writes and throttles, which use `job=~"roadmap-service|roadmap-stage"` today (`:106`, `:325`, `:462`).

### D5: Send each fixture series with the job of its pod

The fixtures of the four series send `job="roadmap-service"` today (`tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml:21,41,43,80,99,111,113,123,125,135,137`, `roadmap_service_activity_hourly_tests.yaml:26,44,54,72,85,97,116,129,142,144`, `browser_tests.yaml:23,25,41,43,62,72,74,84,86`). Replace the label with the job of the pod that sends the series, and add a quiet case with `job="roadmap-service"` for each of the four, so the case that fails on the rules of today is the firing case of the present job. The web-search series of `roadmap_service_activity_hourly_tests.yaml` keep the jobs that #11408 gave them (`:114,127`).

The case with two ended pods and one new pod writes the ended pods as series whose last samples are inside the 30-minute window at the evaluation: the series stop at 65m and 75m of a 90m case, and the new pod runs to 90m. Thus `max by (repo, phase) (last_over_time(...[30m]))` gives 28 and the newest-pod join gives 4, as D2 shows for the two shapes.

## Rejected alternatives

- **Widen the matcher alone and keep `max by (repo, ...)` of `last_over_time`.** The probe of D2 gives 9 from an ended pod where the newest pod gives 2. The gauge of the alternatives check is read over 7 days and the sweep CronWorkflow starts a pod every 5 minutes (`k8s/devops/cronworkflow-roadmap-sweep.yaml:16`), so the window of 7 days holds the last value of hundreds of ended pods, and any of them can fire or hold the alert.
- **Shorten the window to about one run instead of the timestamp join.** The alternatives row runs `roadmap.alternatives.interval_minutes` apart, 239 minutes by default and 20 minutes in the backlog case (`docs/CLUSTER.md:57`), and the alert exists because the row stopped on 2026-10-30 while the value stayed (`k8s/devops/monitoring/prometheus-rules-values.yaml:525-527`). A window of one run drops the alert while the row is suspended and can still read an ended pod of that run.
- **Keep `job="roadmap-service"` beside the new jobs.** The Service pod sends none of the four series (issue cluster query; `docs/CLUSTER.md:55`), so the matcher would keep a job label that matches nothing and hide the next move of a row again.
- **Change `k8s/README.md:388` and the dashboard panel `roadmap-service-telemetry.json:2328` in this change.** The issue names `docs/CLUSTER.md` and the alert rules. The panel selects `job=~"$job"` from the dashboard variable and is not an alert. Both stay as they are.

## Risks / Trade-offs

- The 7-day subquery of `[7d:5m]` adds 2,016 steps for each series in the window. The gauge has 78 series of `roadmap-sweep` in 24 hours (issue data), so the window can hold about 500 series. The rule group of the alternatives alert is evaluated each minute. The plan does not measure the duration of the group evaluation: the implementer measures it after the deploy with `prometheus_rule_group_last_duration_seconds`, and the post-release check of task 4.1 names the query.
- A series that a row pod sends can have a sample with the timestamp of a stale marker at its end, and the probe shows that `timestamp()` of the instant selector could report that marker. The newest-pod join compares timestamps of the same instant selector, so the value that `last_over_time` reads and the timestamp that the join compares belong to the same series.
- The alert `RoadmapServiceAlternativesNotSearching` now stays quiet when the last sweep pod of the repository reported 0 unchecked items, also when an older pod reported more. That is the intended state: the newest pod saw the items.

## Open Questions

- **`docs/CLUSTER.md:55` names `job="roadmap-service"` in two Grafana Explore queries on `devops_cli_github_requests_total` with `row="metrics"`.** The metrics row runs in a pod of `roadmap-metrics`, so those queries read the wrong job as well. The set of this issue is the four series of the table, so this change does not edit them. Recommend a follow-up item for the two queries, or folding them into the item that fixes the other job matchers of `devops_cli_github_requests_total`.
- **The evaluation duration of the 7-day subquery is not measured in this checkout.** Recommend that the implementer check `prometheus_rule_group_last_duration_seconds` for the group `roadmap-service-activity` after the release, and raise the subquery step only with a probe that shows that no sample is missed.
