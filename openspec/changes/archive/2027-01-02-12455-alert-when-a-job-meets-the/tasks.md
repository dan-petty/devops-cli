# Tasks

## 1. Spend-limit recording rule and prompt alert cases

Kind: behavior. One pull request: the promtool cases, the Loki recording rule, the alert rule and
the served-series list.

- [x] 1.1 Update the promtool cases first. In
  `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml`, replace the case
  `The stage counter of a row pod with job roadmap-sweep fires the provider spend limit alert`
  with a case that supplies one sample of `1` for
  `devops_cli:job_spend_limit:count1m{roadmap_job="stage", repo="example/app"}` and no sample of
  `devops_cli_service_stage_jobs_total` or `devops_cli_service_implement_failures_total`, expects
  `RoadmapProviderKeySpendLimit` active at once, and expects it quiet 1 hour after the sample.
  Add a case with the suspended gauge of `row="refine"` and `class="spend_limit"` at 1 and another
  with `class="provider"` at 1, expecting the alert active only for `spend_limit`. Update the
  expected `description` of every `RoadmapProviderKeySpendLimit` case to: A model call of the
  roadmap Service or of a roadmap Job of `<repo>` hit a provider key spend limit (HTTP
  401/402/403) or a spent gateway budget (`budget_exceeded`). A gateway budget resets at the end
  of its period; otherwise a person raises the key limit or changes the key in the gateway
  (docs/CLUSTER.md, Roadmap service). In
  `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, change the case `A spent provider
  key fires for a stage Job, an implement Job and a suspended row; another class and a workstation
  do not` to supply samples of `devops_cli:job_spend_limit:count1m` for
  `roadmap_job="stage"` and `roadmap_job="implement"` beside the suspended row, and update its
  expected annotations to the same description. The promtool run fails on the base because the
  alert still reads the two counters and has the old description.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool`
- [x] 1.2 Add the Loki recording rule `devops_cli:job_spend_limit:count1m` to the group
  `roadmap-job-results` in `k8s/devops/monitoring/loki-rules-values.yaml`. Use the selector and
  pipeline of `devops_cli:job_attempts:count1m` at line 18, capture the failure class with
  `class=(?P<class>\S+)`, filter `class="spend_limit"`, and keep only `roadmap_job` and `repo`
  with `keep roadmap_job, repo [1m]`. Keep the Helm escaping of the `line_format` braces exactly as
  the other rules of the group use it.
  - Verification: `$ uv run pre-commit run check-yaml --all-files`
  - Verification: `$ git grep -n -A2 'devops_cli:job_spend_limit:count1m' -- k8s/devops/monitoring/loki-rules-values.yaml`
- [x] 1.3 Change `RoadmapProviderKeySpendLimit` in group `roadmap-service` of
  `k8s/devops/monitoring/prometheus-rules-values.yaml`: replace its two counter branches with
  `sum by (repo) (sum_over_time(devops_cli:job_spend_limit:count1m[1h])) > 0`, keep
  `or max by (repo) (repo_row_class:devops_cli_service_job_suspended:max{class="spend_limit"}) > 0`,
  `for: 0m` and `severity: critical`. Correct the comment above the alert to name the Loki
  recording rule, the result lines and the jobs it covers (`stage`, `implement`, `refine`,
  `review`, `fix_checks`, `alternatives`) and the suspended gauge, and remove the claim that the
  alert reads the row counters. Change its `description` to: A model call of the roadmap Service
  or of a roadmap Job of `{{ $labels.repo }}` hit a provider key spend limit (HTTP 401/402/403)
  or a spent gateway budget (`budget_exceeded`). A gateway budget resets at the end of its
  period; otherwise a person raises the key limit or changes the key in the gateway
  (docs/CLUSTER.md, Roadmap service).
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`
- [x] 1.4 Add `"devops_cli:job_spend_limit:count1m"` to `SERVED_SERIES` in
  `tests/prometheus/test_k8s_monitoring_alerting.py` beside the other six
  `devops_cli:job_*` series that the Loki ruler remote-writes.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k "served or record"`
- [x] 1.5 Confirm that the new Loki rule keeps the result-line selector that the report uses, by
  the existing selector-agreement test.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_grade_report.py -k recording_rules`
- [x] 1.6 Confirm that the alert rule file names no old counter for this alert.
  - Verification: `! git grep -n -e devops_cli_service_stage_jobs_total -e devops_cli_service_implement_failures_total -- k8s/devops/monitoring/prometheus-rules-values.yaml`

## 2. Alert and stage counter documents

Kind: other. One pull request: the alert row and the stage counter sentence in
`docs/CLUSTER.md`.

- [x] 2.1 Correct the `RoadmapProviderKeySpendLimit` row of the `## Alerting` table in
  `docs/CLUSTER.md`: state that a model call of the Service or of a roadmap Job failed with the
  class `spend_limit`, that the Loki recording rule `devops_cli:job_spend_limit:count1m` counts the
  result lines of `stage`, `implement`, `refine`, `review`, `fix_checks` and `alternatives` by
  `roadmap_job` and `repo`, that a spend-limit result line of the last hour or a suspended row
  holds the alert, and remove the sentence that the stage and implement rows count the failed Job
  in the old counters. Keep the gateway log command and the person step in the `Do this` cell.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Correct the sentence at the end of `Submit and recovery` in `docs/CLUSTER.md` that says
  the row counts each Job in `devops_cli_service_stage_jobs_total`: state that the counter holds
  only the Jobs that the row creates or finds by 409 (`created` and `existed`) and the Jobs that
  ended with no check-in (`evicted`, `deadline`, `failed` and `succeeded`), and no Job that checked
  in itself.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- After every task is ticked, archive the change with
  `uv run devops openspec archive 12455-alert-when-a-job-meets-the`, so the delta requirements
  enter the live specs.
- Pending an agent: after the release that holds this change is deployed and the Loki ruler writes
  `devops_cli:job_spend_limit:count1m`, run the read
  `uv run python -c 'from devops_cli.k8s.logql import query_loki_metrics, resolve_loki_url; print(query_loki_metrics([r"""sum by (roadmap_job, repo) (count_over_time({namespace="devops", container=~"service|stage|prepare|judge|publish|main"} |= "roadmap job result:" | json message | drop __error__, __error_details__ | line_format "{{ or .message __line__ }}" |~ "^roadmap job result: " | regexp "^roadmap job result: job=(?P<roadmap_job>\\S+) repo=(?P<repo>\\S+) item=\\S+ result=\\S+ success=\\S+ class=(?P<class>\\S+) infra=\\S+" | regexp " first_pass=(?P<first_pass>\\S+)" | class="spend_limit" | keep roadmap_job, repo [10m]))"""], resolve_loki_url(), at="2027-01-02T10:25:00Z"))'`
  before Loki retention removes the 2027-01-02 logs, and post in one comment on #12455 the value:
  it is 1 for `roadmap_job="stage"` and `repo="dan-petty/devops-cli"`. That comment holds the line
  `<!-- devops-roadmap-agent-result -->`.
