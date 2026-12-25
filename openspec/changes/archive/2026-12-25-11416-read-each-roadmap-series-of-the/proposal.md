# Proposal: #11416

## Why

Four alert rules of the roadmap Service read a series that the job `roadmap-service` does not send now (#11416). The rows of the Service run in their own pods, and each pod sends the series of its rows with the name of its Workflow as the label `job` (`docs/CLUSTER.md:55`). The selectors of `RoadmapServiceItemStuck` (`k8s/devops/monitoring/prometheus-rules-values.yaml:553`), `RoadmapIssueTwoBranches` (`:563`), the gauge side of `RoadmapServiceAlternativesNotSearching` (`:530`) and `PageTextFetchesFailing` (`:659-671`) still ask for `job="roadmap-service"`, so these alerts cannot fire on the series that exist. The gauge of the alternatives check is read over 7 days and the job `roadmap-service` sent it last on 2026-12-22, so that alert goes silent on 2026-12-29.

The living requirement `The rules read the series of the stage Jobs` of `openspec/specs/roadmap-stage/job/spec.md:228` also says the opposite of the present rules: it asks that each rule on web searches select `job=~"roadmap-service|roadmap-stage"`, while pull request #11408 (merged on 2026-12-25) changed those rules to `job=~"roadmap-service|roadmap-.+"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:510,533`).

## What Changes

- `RoadmapServiceItemStuck` SHALL select `job="roadmap-metrics"` for `devops_cli_roadmap_stalled_items` and SHALL read the samples of the newest metrics pod of each repository, not the maximum over the pods.
- `RoadmapIssueTwoBranches` SHALL select `job="roadmap-sweep"` for `devops_cli_roadmap_issue_branches` and SHALL read the samples of the newest sweep pod of each repository.
- The gauge side of `RoadmapServiceAlternativesNotSearching` SHALL select `job="roadmap-sweep"` for `devops_cli_roadmap_alternatives_unchecked_items` and SHALL read the sample of the newest sweep pod of each repository in its 7-day window. Its counter side keeps `job=~"roadmap-service|roadmap-.+"`.
- `PageTextFetchesFailing` SHALL select `job=~"roadmap-.+"` for `devops_cli_page_text_fetches_total`, and its summary, its description and the log step SHALL name the roadmap Jobs.
- The promtool fixtures SHALL send each of the four series with the job of the pod that sends it, and SHALL hold a case with two ended pods and one new pod that shows that an old value of an ended pod does not fire or hold an alert. For each of the three gauges, one case SHALL evaluate the rule between two steps of its subquery.
- `openspec/specs/roadmap-stage/job/spec.md` SHALL name `job=~"roadmap-service|roadmap-.+"` for the rules on web searches, and SHALL keep `job=~"roadmap-service|roadmap-stage"` for the rules on model requests, GitHub writes and throttles, which the rules of today use (`k8s/devops/monitoring/prometheus-rules-values.yaml:106`, `:325`, `:462`).
- The alert rows and the browser paragraph of `docs/CLUSTER.md`, and the row of `PageTextFetchesFailing` in `k8s/README.md`, SHALL name the jobs that send the series.
- The change alters the alert rules of a manifest and the text that the alerts emit, which a consumer observes: it carries a spec delta for `roadmap-service-alerts`, `browser-alerts` and `roadmap-stage/job`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the three alerts of this issue that are in its groups select the job of the row pod that sends their series and read the samples of the newest pod of each repository; the promtool cases hold the job of that pod; no rule selects the Service's job for a series that only a row pod sends.
- `browser-alerts`: `PageTextFetchesFailing` reads the page fetches of each roadmap Job.
- `roadmap-stage/job`: the rules on web searches select `job=~"roadmap-service|roadmap-.+"`.

## Impact

- Changed manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml` (the selectors, the newest-pod join of the three gauges, and the text of `PageTextFetchesFailing`).
- Changed fixtures: `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `roadmap_service_activity_hourly_tests.yaml`, `roadmap_service_activity_tests.yaml`, `browser_tests.yaml`.
- Changed documents: `docs/CLUSTER.md` (lines 179, 254 and 258) and `k8s/README.md` (line 388).
- Changed living specs: `openspec/specs/roadmap-service-alerts/spec.md`, `openspec/specs/browser-alerts/spec.md`, `openspec/specs/roadmap-stage/job/spec.md`, through the delta of this change.
- No change under `src/`, no new dependency, setting, instrument or alert, and no change to the thresholds of the four rules.

## Feasibility

**Premise verdict:** holds

- The selectors of the four rules ask for `job="roadmap-service"` in this checkout: `k8s/devops/monitoring/prometheus-rules-values.yaml:530` (gauge of `RoadmapServiceAlternativesNotSearching`), `:553` (`RoadmapServiceItemStuck`), `:563` (`RoadmapIssueTwoBranches`) and `:659-671` (`PageTextFetchesFailing`).
- The job of a row pod is the name of its Workflow. `docs/CLUSTER.md:55` (item 12 of the Roadmap service section) states that a pod of Workflow `roadmap-sweep` or `roadmap-metrics` sends the counts and the gauges of its rows over OTLP "with the name of its Workflow as the label `job`". The two Workflows start a pod on a schedule (`k8s/devops/cronworkflow-roadmap-sweep.yaml:16`, `k8s/devops/cronworkflow-roadmap-metrics.yaml:15`), so the count of pods, and of series, grows with each round.
- The four series are instruments that the row pods send with `emit` (`src/devops_cli/telemetry/instruments.py:678-689`, `:468-475`, `ROADMAP_ISSUE_BRANCHES` at `src/devops_cli/telemetry/instruments.py:707-714`, writers at `src/devops_cli/github/metrics.py:1558`, `src/devops_cli/roadmap/alternatives.py:2304`, `src/devops_cli/roadmap/steps/cleanup.py:150`, `src/devops_cli/ai/page_text.py:122-128`), so each carries the `job` of the process that emits it.
- The cluster query of the issue, run on 2026-12-25 at 01:13 UTC, has no row with the job `roadmap-service`: `devops_cli_roadmap_stalled_items` has 2,387 series of `roadmap-metrics`, `devops_cli_roadmap_issue_branches` 5,885 of `roadmap-sweep`, `devops_cli_roadmap_alternatives_unchecked_items` 78 of `roadmap-sweep`, `devops_cli_page_text_fetches_total` 14 of `roadmap-alternatives` and 2 of `roadmap-refine`. The same query on 2026-12-25 at 15:15 UTC gives one more sender: `devops_cli_page_text_fetches_total` has 1 series of `roadmap-task`. So a list of job names is out of date on the day of the plan.
- A row pod sends all samples of one gauge and repository at one time. On 2026-12-25 no pod of the last 6 hours had two sample times for one repository, for the stalled items and for the issue branches (`max by (instance, repo) (...) - min by (instance, repo) (...) > 0` over `max_over_time(timestamp(x)[6h:5m])` gives no series).
- A row pod sends no series for a phase or an issue that has nothing to count: the reset to 0 in `_emit_item_phases` (`src/devops_cli/github/metrics.py:1540-1565`) and `_emit_issue_branches` (`src/devops_cli/roadmap/steps/cleanup.py:143-151`) reads a variable of the process, which is empty in a new pod. On 2026-12-25 the 30 minutes before the query held 9 issues of one repository, and its newest sweep pod had 8.
- The fixture cases hide the fault: every case of the four series sends `job="roadmap-service"` (`tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml:21,41,43,135`, `roadmap_service_activity_hourly_tests.yaml:26`, `browser_tests.yaml:23,25`). The test harness writes each group to a rule file beside a copy of the fixture and runs `promtool test rules` on the copy (`tests/prometheus/test_k8s_monitoring_alerting.py:838-844`).
- The requirement of the living spec contradicts the rules: `openspec/specs/roadmap-stage/job/spec.md:228` requires `job=~"roadmap-service|roadmap-stage"` on the rules on web searches, and the rule `RoadmapServiceWebSearchRefused` uses `job=~"roadmap-service|roadmap-.+"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:510,512`). Pull request #11408 (merged) changed that rule, the same group and the fixtures, and did not change the requirement; the files of that pull request are `docs/CLUSTER.md`, `k8s/README.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, the archived change folder of #11323, `openspec/specs/roadmap-service-alerts/spec.md` and the two activity fixtures.
- The runbook sends the reader to the wrong job: `docs/CLUSTER.md:179` says the rule counts the job `roadmap-service`, `:254` says the rules read `devops_cli_page_text_fetches_total` of the Service (`job="roadmap-service"`), and `:258` says the alert counts the page fetches of the Service.
- The issue names #11126 as work that must merge first. #11126 is closed with the state reason `completed`, and its newest-pod pattern is in this checkout at `k8s/devops/monitoring/prometheus-rules-values.yaml:147-156` and `:412-421`. No part of this change is blocked.
- The census of the set that the issue names, "every rule that selects `job="roadmap-service"` for a series that only a row pod sends", ran in this checkout: 11 metric names are selected with `job="roadmap-service"` in `k8s/devops/monitoring/prometheus-rules-values.yaml`. Each member:

  | Series | Sender | Decision |
  | --- | --- | --- |
  | `devops_cli_roadmap_stalled_items` | `roadmap-metrics` pod | restrict to `roadmap-metrics` |
  | `devops_cli_roadmap_issue_branches` | `roadmap-sweep` pod | restrict to `roadmap-sweep` |
  | `devops_cli_roadmap_alternatives_unchecked_items` | `roadmap-sweep` pod | restrict to `roadmap-sweep` |
  | `devops_cli_page_text_fetches_total` | the pods of each roadmap Job that fetches a page | select `job=~"roadmap-.+"` |
  | `devops_cli_service_budget_limit_requests` | the Service pod (`:290-292`) and row pods (`docs/CLUSTER.md:55`) | allowlist: the Service sends it too |
  | `devops_cli_service_job_create_refused` | the Service probe (`:86-89`) and a row pod create | allowlist: the Service sends it too |
  | `devops_cli_service_state_unkept` | the Service pod (`src/devops_cli/server/service.py:202-219`) | allowlist: the Service sends it |
  | `devops_cli_service_triggers_total` | the Service webhook route (`src/devops_cli/server/routes/webhooks.py:442`) | allowlist: the Service sends it |
  | `devops_cli_service_webhook_deliveries_total` | the Service `/metrics` (`:398-402`) | allowlist: the Service serves it |
  | `scrape_samples_scraped` | the Service `/metrics` scrape (`:387-391`) | allowlist: the scrape of the Service pod |
  | `up` | the Service pod scrape target (`:1403`) | allowlist: the scrape of the Service pod |

  The command of the census is in task 3.1 of this change: on this base it counts these 11 names, and on the tree that holds the fix it counts the 7 names of the Service series alone.
- A probe of the two shapes with `promtool` 3.17.0 (`.data/agent/scratch/probe/test.yaml`, not committed) shows that a wider matcher alone reads the value of an ended pod and that the newest-pod join reads the value of the newest pod: with `devops_cli_roadmap_alternatives_unchecked_items{job="roadmap-sweep"}` from `pod-old-1` at 9, `pod-old-2` at 7 and `pod-new` at 2, `max by (repo) (last_over_time(...[7d]))` gives 9 and the timestamp join gives 2. The join with `max_over_time(timestamp(x)[7d:5m])` alone misses a sample that is younger than the last step of the subquery: at 91m it does not read a sample of 91m, and at 95m it does. With `timestamp(x) or max_over_time(timestamp(x)[7d:5m])` it reads the sample at 91m.

## Existing Tool Considered

The alternatives check of the issue found no tool, with the verdict `none` and no tool named. The change edits the project's own alert selectors, its promtool fixtures, its living specs and its runbook, and no open tool or library does that. The plan builds a small change instead. Cost: about 20,000 tokens to build, 5,000 tokens to keep and fix, and 2 hours elapsed. Internal code deleted: none; the change edits expressions and text in place.
