# Tasks

## 1. The results-missing alert condition (behavior)

- [ ] 1.1 Add the promtool cases of the new condition to `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` (with `interval: 1h`, one case for each of the three): at least 5 ended runs of `roadmap-alternatives`, `roadmap-implement`, `roadmap-refine` and `roadmap-stage` in `argo_workflows_workflowtemplate_triggered_total{name=..., phase=~"Succeeded|Failed|Error", exported_namespace="devops"}` with no `devops_cli:job_attempts:count1m` sample in 3 hours and `up{job="roadmap-service"}` at 1, expecting `RoadmapJobResultsMissing` active at an evaluation time at least 15 minutes past the last result sample; the same series with no ended run in 3 hours, expecting none; and 5 or more ended runs of `roadmap-sweep` alone in 3 hours, expecting none
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool` (the case with no ended run fails on the rule of today, which reports the alert active)
- [ ] 1.2 Change the alert `RoadmapJobResultsMissing` in group `roadmap-job-grades` of `k8s/devops/monitoring/prometheus-rules-values.yaml`: add the branch `and (sum(increase(argo_workflows_workflowtemplate_triggered_total{exported_namespace="devops",name=~"roadmap-(alternatives|implement|refine|stage)",phase=~"Succeeded|Failed|Error"}[3h])) >= 5)` to its expression, change its `for` to `15m`, and rewrite its summary and description to name the four templates and the 15-minute hold time, keeping the description's suffix `(docs/CLUSTER.md, Roadmap service)`
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k "promtool or rounds"`
- [ ] 1.3 Update the expected annotations of the existing `RoadmapJobResultsMissing` case at `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` (the case of #5919) to the new summary and description, so the firing case still passes with the new text
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool`

## 2. The alerting rows of the documents (documents)

- [ ] 2.1 Change the row of `RoadmapJobResultsMissing` in the `## Alerting` table of `k8s/README.md`: the fires-when cell names the 5 ended runs of the four templates in 3 hours from `argo_workflows_workflowtemplate_triggered_total` in addition to the missing result sample, the `For` cell becomes `15m`, and the last cell says that a quiet Service does not fire the alert
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k "alerting_table or renders_every_cell"`
- [ ] 2.2 Change the row of `RoadmapJobResultsMissing` in `docs/CLUSTER.md` to the same condition, with `15m` in the `For` column
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- The archive of this change writes the delta of `specs/prometheus-job-grades/spec.md` into `openspec/specs/prometheus-job-grades/spec.md`, so the requirement of that file names the ended-run condition and the hold time after the merge.

- Pending an agent: read the merged rule of `main` with `git show origin/main:k8s/devops/monitoring/prometheus-rules-values.yaml | grep -A 14 'alert: RoadmapJobResultsMissing'`, and post the result in one comment that holds the line `<!-- devops-roadmap-agent-result -->`.
