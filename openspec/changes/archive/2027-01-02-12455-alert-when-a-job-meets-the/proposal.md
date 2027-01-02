# Proposal

## Why

The critical alert `RoadmapProviderKeySpendLimit` did not fire when a stage Job failed because the
provider account had too few credits (#12455). The alert reads two counters that the row pods send,
and a row counts a stage Job only when it recovers a stale check-out; a Job that checks itself in,
including a failed Job that writes `result=failed class=spend_limit`, is not counted. The suspended
gauge needs `service.max_failed_rounds` failed rounds of a row, so it misses one failed Job. In the
7 days to 2027-01-02 10:40 UTC the issue reports 15 failed stage Jobs in Loki against 0 in the
counter and 14 failed implement Jobs against 4.

## What Changes

- Add one Loki recording rule `devops_cli:job_spend_limit:count1m` to the group `roadmap-job-results`
  in `k8s/devops/monitoring/loki-rules-values.yaml`. It uses the selector and pipeline of
  `devops_cli:job_attempts:count1m`, captures the failure class, filters `class="spend_limit"`, and
  keys the one-minute count by `roadmap_job` and `repo`. It therefore covers the jobs `stage`,
  `implement`, `refine`, `review`, `fix_checks` and `alternatives`.
- Replace the two counter terms of `RoadmapProviderKeySpendLimit` in
  `k8s/devops/monitoring/prometheus-rules-values.yaml` with
  `sum by (repo) (sum_over_time(devops_cli:job_spend_limit:count1m[1h])) > 0`. Keep the suspended
  gauge term `max by (repo) (repo_row_class:devops_cli_service_job_suspended:max{class="spend_limit"}) > 0`,
  the severity `critical` and `for: 0m`.
- Correct the comment and the description of the alert to name a roadmap Job and the result-line
  signal, and remove the claim that the alert reads the two row counters.
- Update the promtool cases in `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml` and
  `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` to the recorded series and the new
  alert text, and add `devops_cli:job_spend_limit:count1m` to `SERVED_SERIES` in
  `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Correct the alert row of `RoadmapProviderKeySpendLimit` and the stage counter sentence in
  `docs/CLUSTER.md`.
- Correct the specs `roadmap-service-alerts`, `prometheus-job-grades` and `roadmap-stage/job`
  through the delta of this change. The stage counter requirement states that the counter holds
  only the Jobs that the stage row creates or finds by 409, and the Jobs that ended with no
  check-in.
- Add no counter, no Python code, no command, no option and no tool. The change fits one pull
  request.
- Left out: a pytest test that renders `k8s/devops/monitoring/loki-rules-values.yaml` and asserts
  the rule and its `class="spend_limit"` filter. `docs/TESTING.md`, "Which change gets a test",
  refuses a test that asserts a value of a manifest or a config file. Its proof is
  `uv run pre-commit run check-yaml --all-files`, the `git grep` task of the plan, the existing
  selector-agreement test in `tests/roadmap/test_job_grade_report.py`, and the live LogQL read
  after the release.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: `RoadmapProviderKeySpendLimit` fires on the recorded spend-limit series
  or the suspended gauge; its text and promtool cases name roadmap Jobs; the row-pod case
  requirement no longer claims a raw row-pod counter case for this alert.
- `prometheus-job-grades`: a new Loki recording rule counts result lines with `class="spend_limit"`
  by `roadmap_job` and `repo`.
- `roadmap-stage/job`: the stage-Jobs counter requirement states which Job ends
  `devops_cli_service_stage_jobs_total` counts.

## Impact

- `k8s/devops/monitoring/loki-rules-values.yaml`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml`
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`
- `tests/prometheus/test_k8s_monitoring_alerting.py`
- `docs/CLUSTER.md`
- `openspec/specs/roadmap-service-alerts/spec.md`,
  `openspec/specs/prometheus-job-grades/spec.md` and
  `openspec/specs/roadmap-stage/job/spec.md` (written by the archive of this change)

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the checkout and the tools of the plan run (commit `ab8126d27`,
`promtool, version 3.17.0`):

- `src/devops_cli/roadmap/stage/stage_submit.py:174` defines `_count`, which adds to
  `devops_cli_service_stage_jobs_total`. Its only call sites are
  `stage_submit.py:291` in `recover_stage_checkout`, after the Service checks in for a Job that
  ended with no check-in, and `stage_submit.py:432` in `run_stage_round`, for the `created` and
  `existed` results of a create or a 409.
- The normal check-in at `src/devops_cli/roadmap/stage/stage_job.py:221` writes
  `stage.job_result`, clears the check-out and releases the claim, and calls no counter. So a
  failed stage Job that checks in itself writes its result line with `class=spend_limit` and is
  absent from the counter, as the issue reports (15 failed stage Jobs in Loki, 0 in the counter).
- `k8s/devops/monitoring/prometheus-rules-values.yaml:356-360` shows the alert reading
  `devops_cli_service_stage_jobs_total{result="failed", class="spend_limit"}`,
  `devops_cli_service_implement_failures_total{class="spend_limit"}` and the suspended gauge.
- `k8s/devops/monitoring/loki-rules-values.yaml:15-20` shows the group `roadmap-job-results`
  parsing the result lines with `class=\S+` without capturing the class, so no series carries
  `class="spend_limit"`. All six existing rules are 1-minute counts or sums with `interval: 1m`.
- The result line format with `class=<class>` is in `src/devops_cli/roadmap/job_result.py` and the
  existing promtool fixtures; `tests/prometheus/test_k8s_monitoring_alerting.py:315` lists the
  series that the stack serves. `promtool test rules` runs offline with the pinned promtool.
- The live Loki counts in the issue and the historical query of 2027-01-02 are issue data and a
  read of the cluster. The plan has no cluster, metric store or provider access, so the live LogQL
  read is a post-merge task of an agent.

## Existing Tool Considered

The alternatives block of the issue records `none`, and no open external tool or library covers a
Loki result-line count in this repository. The change uses the existing Loki ruler in
`k8s/devops/monitoring/loki-rules-values.yaml`, the Prometheus alert rules and promtool unit tests
that the repository already runs, and the existing Loki result-line pipeline in
`src/devops_cli/roadmap/job_result.py`. It adds one recording rule and edits one alert, with no new
tool, library or Python code. Internal code deleted: the two old counter terms of the
`RoadmapProviderKeySpendLimit` expression in `k8s/devops/monitoring/prometheus-rules-values.yaml`
and the stale sentences that say the alert reads them.
