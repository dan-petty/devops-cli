# Proposal: #10492

## Why

SLO 2 (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml`) counts only the Jobs of the pattern
`devops-cli-(implement|runner)-.+`. The implement work now runs as the Argo Workflow
`roadmap-implement`, which makes no Job. The other rows of CronJob `devops-cli-runner`
(fix-checks, fix-conflict, docs-audit, infra-plan, infra-apply) and the review Jobs
`review-<pull>-<head>` are not in the pattern. So the SLI reads no event, `or vector(1)` makes its
error ratio 0, and alert `RunnerJobsDuration` cannot fire.

Pull request #10521 (issue #10339) changes the window filter of each query. This change changes only the `job_name` pattern and keeps the time filter that the queries hold on the base, with or without #10521.

## What Changes

- The `error_query` and `total_query` of SLO 2 count the runner Jobs of each row of CronJob
  `devops-cli-runner` and the review Jobs:
  `(devops-cli-(implement|runner|fix-checks|fix-conflict|docs-audit|infra-plan|infra-apply)-.+|review-[0-9]+-[0-9a-f]+)`.
- A Job with no completion time, including a failed Job, counts in neither query. The queries keep
  that rule, and the promtool case file locks it.
- The SLO 2 description, the SLO 2 row and the sentence under the Service levels table of
  `k8s/README.md` name the counted rows and the review Jobs and state that a failed Job does not
  count. The `RunnerJobsDuration` page row reads the runner Jobs of each counted kind.
- The promtool case file `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`
  holds a firing case for a slow Job of each counted kind and a case with a failed Job whose
  completion time is 0.
- The rendered Sloth rules in `k8s/devops/monitoring/prometheus-rules-values.yaml` follow.
- The project review fact `prometheus.runner_jobs_slo2` of
  `src/devops_cli/roadmap/project_review/catalog.yaml` counts the same Jobs and leaves out a
  failed Job, and its definition text follows.
- The copy of the two queries in `k8s/monitoring/dashboards/services.toml` of dan-petty/homelab
  changes after the release in dan-petty/homelab#1736.

This change fits one pull request.

## Capabilities

- `product-monitoring-content`: the SLO 2 queries, the SLO 2 text, the `RunnerJobsDuration` alert
  cases and the project review SLO 2 fact.

## Impact

SLO 2 and alert `RunnerJobsDuration` read the runner Jobs that end now, so a slow review, fix,
infra or docs Job can fire the alert. The project review reads the same Jobs for SLO 2. The
homelab dashboard copy shows the old pattern until the follow-up pull request.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/k8s/cluster_job.py:89` defines `RUNNER_TEMPLATE` for CronJob `devops-cli-runner`
  and container `runner`.
- `src/devops_cli/roadmap/review_row.py:70-75` `review_job_name` gives `review-<pull>-<head>`, with
  the head in lower case.
- `src/devops_cli/github/repo_ref.py:71-76` holds the rows fix-checks, fix-conflict, review,
  infra-plan, infra-apply and docs-audit, and `src/devops_cli/github/repo_ref.py:189` `unit_name`
  gives `devops-cli-<row>-<...>`.
- `RunnerUnit` sites: `src/devops_cli/roadmap/fix_checks_row.py:334` and `:356`,
  `src/devops_cli/roadmap/review_row.py:104`, `src/devops_cli/roadmap/steps/docs_audit.py:196`,
  `src/devops_cli/roadmap/steps/infra_plan.py:70` and
  `src/devops_cli/roadmap/steps/infra_apply.py:95`. `src/devops_cli/commands/roadmap_jobs.py:1086-1095`
  starts the implement runner Job with `TemplateName.RUNNER`, and
  `src/devops_cli/commands/k8s/cluster_jobs.py:123` names the manual runner Job
  `devops-cli-runner-*`.
- Probe over one real name of each of the 8 kinds: the old pattern matches 2 of 8 names and the
  new pattern matches 8 of 8 names. The 8 kinds are implement, runner, fix-checks, fix-conflict,
  docs-audit, infra-plan, infra-apply and review.
- `k8s/devops/monitoring/prometheus-rules-values.yaml:1944` holds the old pattern in the rendered
  `runner-jobs-duration` recordings. The rendered rules read no review, fix, infra or docs Job.
- `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:6-7` and `k8s/README.md:301` record that
  kube-state-metrics gives `kube_job_status_completion_time` 0 while a Job has no end, and the
  total query filters `> 0` at `runner-jobs-duration.yaml:34` (#10521 changes it to a filter on `time() - {{.window}}`, which also leaves out a value of 0). promtool 3.17.0 runs the promtool
  cases.
- The issue gives the live cluster counts of 3 days (2026-12-17): 101 succeeded and 2 failed review
  Jobs, 35 and 58 infra-plan, 19 fix-conflict, 5 docs-audit, 2 fix-checks, and 0 implement and
  runner Jobs.

## Existing Tool Considered

Sloth renders the SLO spec into Prometheus rules, and promtool tests the generated rules. The
PromQL label matcher `job_name=~"..."` covers the need, so the change builds no code. The
alternatives check of 2026-12-17 found no external tool that selects the units of SLO 2 or that
makes a failed Job count. The change deletes no internal code.
