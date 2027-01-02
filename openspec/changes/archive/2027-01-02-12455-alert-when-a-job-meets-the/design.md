# Design

## Context

See `proposal.md` - Why. The alert `RoadmapProviderKeySpendLimit` is at
`k8s/devops/monitoring/prometheus-rules-values.yaml:356-366`. Its expression reads
`devops_cli_service_stage_jobs_total{result="failed", class="spend_limit"}` and
`devops_cli_service_implement_failures_total{class="spend_limit"}` (`:358-359`), and the recorded
suspended gauge (`:360`). The stage counter is incremented by `_count` at
`src/devops_cli/roadmap/stage/stage_submit.py:174`; its only call sites are
`stage_submit.py:291`, in `recover_stage_checkout` after the Service checks in for an ended Job
that had no check-in, and `stage_submit.py:432`, for `created` and `existed`. A stage Job that
checks in itself calls `check_in` at `src/devops_cli/roadmap/stage/stage_job.py:221` and no
counter. The implement failure counter likewise counts the Job after a round reports it, so the
two counters miss the normal end of a failed Job.

The Loki ruler group `roadmap-job-results` at
`k8s/devops/monitoring/loki-rules-values.yaml:15-35` already reads the result lines described in
`src/devops_cli/roadmap/job_result.py:8` and its shared selector and pipeline
(`job_result.py:75-90`). Its `devops_cli:job_attempts:count1m` rule at line 18 parses
`class=\S+` without capturing the class, so no series carries the spend-limit class.

## Goals / Non-Goals

**Goals:**

- The alert fires for a repository when a roadmap Job result line with `class=spend_limit` is in
  the last hour, and stays quiet for another class and for a workstation series.
- The change adds one Loki recording rule and edits one Prometheus alert, with no Python code.
- The promtool cases of the alert prove firing from the new series, its end 1 hour after the
  sample, the suspended-gauge branch, and the quiet cases.
- The documents and the three specs state the result-line signal, the jobs it covers, and the
  ends that the stage counter holds.

**Non-Goals:**

- No new Python counter, metric, command, setting, alert or tool.
- No change of `RoadmapServiceJobsFailing`, the suspended gauge, the other recording rules of
  `roadmap-job-results`, or the dashboards.
- No change of the failure taxonomy or of the classification of `spend_limit`.

## Decisions

- **One new Loki recording rule keyed by `roadmap_job` and `repo`.** It copies the selector and
  pipeline of `devops_cli:job_attempts:count1m` at
  `k8s/devops/monitoring/loki-rules-values.yaml:18`, changes `class=\S+` to
  `class=(?P<class>\S+)`, filters `class="spend_limit"`, and keeps `roadmap_job, repo`. The result
  line of `src/devops_cli/roadmap/job_result.py:8` holds `class=<class>`, and the issue's 7-day
  Loki query shows `class=spend_limit` on the failed stage and implement Jobs. One series covers
  `stage`, `implement`, `refine`, `review`, `fix_checks` and `alternatives`, because each writes
  the same result line.
- **The alert reads `sum by (repo) (sum_over_time(devops_cli:job_spend_limit:count1m[1h])) > 0`.**
  The recording rule emits a one-minute count with an interval of 1 minute, so the sum over the
  last hour is positive for 1 hour after the last result line. This replaces the two counter
  terms that the issue shows at 0 for failed Jobs that check in. The suspended gauge branch stays
  as it is at `prometheus-rules-values.yaml:360`, because a row that the Service suspends still
  has no Job result line until its next round.
- **The new series name is added to `SERVED_SERIES` in
  `tests/prometheus/test_k8s_monitoring_alerting.py:315-560`.** The test
  `test_each_product_rule_expression_names_only_served_series` refuses a rule that selects a
  series not listed there, and the Loki ruler already serves the other six `devops_cli:job_*`
  series through the same list at line 542.
- **The promtool cases use the recorded series directly.** `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml`
  is the case file of groups `roadmap-service-recording` and `roadmap-service` (the tuple in
  `tests/prometheus/test_k8s_monitoring_alerting.py:194-197`). A case supplies
  `devops_cli:job_spend_limit:count1m{roadmap_job="stage", repo="example/app"}` at 1 and expects
  the alert in the next minute and no alert 1 hour after the sample. The existing cases in
  `roadmap_service_tests.yaml` that use the old counters are changed to the new series, and the
  expected `description` annotation is changed in both files.
- **The stage counter sentence states what `_count` counts.** `stage_submit.py:174-180` and its
  call sites `:291` and `:432` show that `devops_cli_service_stage_jobs_total` holds `created` and
  `existed`, and the recovered ends `evicted`, `deadline`, `failed` and `succeeded` of a Job that
  ended with no check-in. It holds no end that a Job wrote in its own check-in. This corrects the
  sentence of `openspec/specs/roadmap-stage/job/spec.md:267` and the matching sentence in
  `docs/CLUSTER.md:127`.

## Rejected alternatives

- **Add a Python counter in the Job pod.** A Job pod lives for seconds, and its first counter
  sample has no earlier value, so an `increase` can miss it. `docs/TELEMETRY.md:114-116` states
  that a pod loses a count that it makes before its first scrape because `increase()` does not
  count the first sample. The option also adds code that the issue does not want. The result
  lines and the Loki ruler already hold the class.
- **Add the `class` label to `devops_cli:job_attempts:count1m`.** That series feeds all the grade
  rules at `k8s/devops/monitoring/prometheus-rules-values.yaml:1175-1375` without a class label;
  adding the class would multiply the grade series and change their grouping. A separate series
  leaves the grade rules and their selectors unchanged.
- **Add a pytest that parses `k8s/devops/monitoring/loki-rules-values.yaml`.** Rejected by
  `docs/TESTING.md:84`: a new test does not read a committed manifest or config file, and
  `docs/TESTING.md:89` names the validator commands instead. The existing selector-agreement test
  in `tests/roadmap/test_job_grade_report.py:472` still checks the new rule because it reads every
  result-line selector in the file. The proof of the rule content is
  `uv run pre-commit run check-yaml --all-files`, the `git grep` task, and the live LogQL read
  after the release.

## Risks / Trade-offs

- **A Loki ruler that is not running gives no new series, so the alert stays quiet.** The existing
  `RoadmapJobResultsMissing` alert in `k8s/devops/monitoring/prometheus-rules-values.yaml:1443`
  reports a missing result series while runs end, and the promtool case `RoadmapJobResultsMissing`
  of `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` covers the missing series.
- **A wrong LogQL filter is not caught by `pint` or `check-yaml`.** `check-yaml` checks the YAML
  shape only. The existing selector test in `tests/roadmap/test_job_grade_report.py:472` pins the
  selector, the `git grep` task shows the class filter and the `roadmap_job`/`repo` keep list, and
  the post-merge live LogQL query on the 2027-01-02 window proves the deployed rule returns 1 for
  the stage Job.
- **A long series lifetime after the last failure.** The alert stays active for 1 hour after the
  last matching sample, which the issue asks for as the acceptance criterion. A later spend-limit
  result line restarts the hour.
- **The live Loki query of the historical window depends on Loki retention.** The plan states
  that the read must run before retention removes the 2027-01-02 logs; the task names the window
  and the expected result.

## Open Questions

None.
