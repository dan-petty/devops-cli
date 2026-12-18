# Design

## Decisions

**Units.** SLO 2 counts the runner Jobs of each row of CronJob `devops-cli-runner` and the review
Jobs. Both queries of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` use the pattern
`(devops-cli-(implement|runner|fix-checks|fix-conflict|docs-audit|infra-plan|infra-apply)-.+|review-[0-9]+-[0-9a-f]+)`.
PromQL anchors `=~` on the whole label value, so the pattern matches the whole Job name. The set is
the 8 kinds that the issue names: implement, runner, fix-checks, fix-conflict, docs-audit,
infra-plan, infra-apply and review. Evidence: `src/devops_cli/k8s/cluster_job.py:89`,
`src/devops_cli/roadmap/review_row.py:70-75`, `src/devops_cli/github/repo_ref.py:71-76` and
`:189`, `src/devops_cli/roadmap/fix_checks_row.py:334` and `:356`,
`src/devops_cli/roadmap/review_row.py:104`, `src/devops_cli/roadmap/steps/docs_audit.py:196`,
`src/devops_cli/roadmap/steps/infra_plan.py:70`,
`src/devops_cli/roadmap/steps/infra_apply.py:95`,
`src/devops_cli/commands/roadmap_jobs.py:1086-1095` and
`src/devops_cli/commands/k8s/cluster_jobs.py:123`. A probe over one real name of each kind gives
`old=2/8 new=8/8`.

The implement Workflow also has a name `devops-cli-implement-*`
(`src/devops_cli/roadmap/implement/implement_submit.py:719`,
`src/devops_cli/k8s/cluster_job.py:465-466`), but a Workflow has no `kube_job_status_start_time` or
`kube_job_status_completion_time` series, so the pattern counts no Workflow run. A manual implement
Job still matches (`src/devops_cli/commands/roadmap_jobs.py:1086-1095`).

**Failed Job.** A failed Job has `kube_job_status_completion_time` 0 while it has no end
(`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:6-7`, `k8s/README.md:301`). The total query
keeps its completion filter (`> 0` at `runner-jobs-duration.yaml:34`; the filter of #10521 on `time() - {{.window}}` also leaves out 0), so it leaves the failed Job out. The error query
computes `completion - start >= 3600` (`runner-jobs-duration.yaml:29-31`); with completion 0 the
difference is negative, below 3,600 s, so the failed Job is no error event either. The Sloth queries
need no new filter. The promtool case with a failed Job beside one slow completed Job records the
ratio of the one completed Job and locks the rule. The SLO text states the rule.

**Project review fact.** The fact `prometheus.runner_jobs_slo2` restates the SLO 2 pattern and
definition (`src/devops_cli/roadmap/project_review/catalog.yaml:468-485`). With the old pattern it
counts no review, fix, infra or docs Job. It also counts a failed Job as a good event:
`max_over_time(completion)` is 0, and `0 - start < 3600` is true. Change its pattern to the same
one, filter `max_over_time(kube_job_status_completion_time[...]) > 0` on the numerator and the
denominator, and update the definition text. A promtool test of the fact fails before the change
on a slow review Job and a failed implement Job.

**Text.** The description of `runner-jobs-duration.yaml:19-25`, the SLO 2 row (`k8s/README.md:296`)
and the sentence under the table (`k8s/README.md:301`) name the counted rows and the review Jobs
and state that a failed Job does not count. They keep the statement that a window with no completed
runner Job reads an error ratio of 0; the requirement `SLO 2 text states the zero ratio of a window
with no completed Job` of `product-monitoring-content` holds that statement. The
`RunnerJobsDuration` page row (`k8s/README.md:360`) changes its `Do this` from
`component=roadmap-implement` to a selector that reads each counted kind: each row carries the
component `roadmap-<row>` (`src/devops_cli/k8s/cluster_job.py:575-588`), and
`app.kubernetes.io/name=devops-cli-job` is on each cluster Job
(`src/devops_cli/k8s/cluster_job.py:40-41` and `:466`).

## Rejected alternatives

- **Count the run time of Workflows `roadmap-implement` and `roadmap-stage` with
  `argo_workflows_workflowtemplate_runtime_bucket`.** The metric name occurs 0 times in the
  repository (a `git grep` finds no line), and `SERVED_SERIES` of
  `tests/prometheus/test_k8s_monitoring_alerting.py:284-285` holds only `argo_workflows_gauge` and
  `argo_workflows_workflowtemplate_triggered_total` for the Workflows controller. It would also
  drop the runner Jobs of the other rows that end now: the issue counts 101 succeeded and 2 failed
  review Jobs, 35 and 58 infra-plan, 19 fix-conflict, 5 docs-audit and 2 fix-checks in 3 days. SLO
  2 and alert `RunnerJobsDuration` name runner Jobs.
- **Count both the runner Jobs and the Workflow run time.** This mixes a Job completion gauge with
  a histogram bucket, and the Workflow metric is not served (above). It also needs a new name for
  SLO 2 and alert `RunnerJobsDuration`, which the issue does not ask for. The issue asks to fix the
  runner Job pattern.
- **Use a separate selector for the review Jobs.** One anchored regex matches the 8 kinds (probe
  8/8) and keeps one pattern in `error_query` (two selectors), `total_query` (one) and the fact
  (four). A separate selector repeats the pattern in each place.
- **Count a failed Job as an error event.** The SLO measures the duration of a Job that ends. A
  failed Job has no end (`runner-jobs-duration.yaml:6-7`), so it has no duration, and the error
  query's subtraction gives a negative value (`runner-jobs-duration.yaml:29-31`). Counting it as an
  error turns a duration SLO into a success SLO.
- **Count a failed Job with its start time and failure time.** kube-state-metrics gives
  `kube_job_status_failed` as a 0/1 gauge (`src/devops_cli/grafana/service_dashboard.py:1040`) and
  no failure timestamp. The two Job time gauges are `kube_job_status_start_time` and
  `kube_job_status_completion_time` (`runner-jobs-duration.yaml:6-7`), so the query cannot compute
  the duration of a failed Job.
- **Change the copy of the two queries in `k8s/monitoring/dashboards/services.toml` of
  dan-petty/homelab in this change.** That file is in another repository. `k8s/README.md:291` says
  that the environment tree reads the spec that the release ships, so the copy changes after the
  release in dan-petty/homelab#1736.
- **Change the window of each query in this change.** Pull request #10521 (issue #10339) is about the window of
  each query, and the issue says that this problem differs from it. The queries keep
  `[{{.window}}]`.

## Open Questions

None.
