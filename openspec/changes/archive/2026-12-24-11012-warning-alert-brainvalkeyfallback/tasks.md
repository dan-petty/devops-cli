# Tasks

## 1. The two brain-reading pods send the cache password

Kind: manifests. Reads: `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, `k8s/devops/workflowtemplate-roadmap-docs.yaml`, `k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`, `k8s/devops/cronjob-roadmap-incident.yaml`, `k8s/devops/workflowtemplate-roadmap-split.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`.

The census of `design.md` ("Decision 1") counts five pods whose `job` matches the selector of `BrainValkeyFallback` and which mount the cache configuration with no `DEVOPS_CLI_VALKEY_PASSWORD`. This group gives the credential to the two that read the brain and leaves the three that read no entry of the brain as they are.

- [x] 1.1 Run the census probe of `design.md` ("Context") in the repository root and confirm its five lines, one for each of `roadmap-docs`, `roadmap-metrics`, `roadmap-sweep`, `roadmap-usage-errors` and `roadmap-incident`.
  - Verification: `$ for f in k8s/devops/workflowtemplate-*.yaml k8s/devops/cronjob-*.yaml; do svc=$(grep -A1 "name: OTEL_SERVICE_NAME" "$f" | grep "value:" | sed 's/.*value: *//' | sort -u | tr '\n' ','); case "$svc" in roadmap-*) grep -q "DEVOPS_CLI_VALKEY_PASSWORD" "$f" || echo "NO-PW $(basename $f) ($svc)";; esac; done`
- [x] 1.2 In `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, add the `env` entry `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli`, key `VALKEY_SWEEP_PASSWORD`, `optional: true`, beside the `devops-cli` App key of the container at lines 77-81. Use the entry that `k8s/devops/workflowtemplate-roadmap-split.yaml` holds. Change nothing else in the file: keep the args, the volumes, the mounts, the labels and `OTEL_SERVICE_NAME: roadmap-sweep`.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.3 In `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, add the same `env` entry beside the `devops-cli` App key of the container. Change nothing else in the file.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.4 Run the census probe of task 1.1 again and confirm that its lines are now `roadmap-docs`, `roadmap-usage-errors` and `roadmap-incident` only: the three members of the census that `design.md` ("Decision 1") allowlists with a reason. No line prints for `roadmap-sweep` or `roadmap-metrics`.
  - Verification: `$ for f in k8s/devops/workflowtemplate-*.yaml k8s/devops/cronjob-*.yaml; do svc=$(grep -A1 "name: OTEL_SERVICE_NAME" "$f" | grep "value:" | sed 's/.*value: *//' | sort -u | tr '\n' ','); case "$svc" in roadmap-*) grep -q "DEVOPS_CLI_VALKEY_PASSWORD" "$f" || echo "NO-PW $(basename $f) ($svc)";; esac; done`

## 2. A process that holds no shared tier counts source

Kind: behavior. Reads: `src/devops_cli/roadmap/stores/brain_issues.py`, `src/devops_cli/valkey/tiered.py`, `tests/roadmap/stores/test_brain_issues.py`, `docs/TELEMETRY.md`, `openspec/specs/project-brain/shared-cache/spec.md`. Changes: `src/devops_cli/valkey/tiered.py`, `src/devops_cli/roadmap/stores/brain_issues.py`, `tests/roadmap/stores/test_brain_issues.py`.

`brain_issues._refusal` returns `BrainRead.FALLBACK` whenever the shared tier does not answer (`src/devops_cli/roadmap/stores/brain_issues.py:336-342`), including a process that holds no shared tier at all. `TieredMapping.__getitem__` counts `source` in that case and `fallback` only when the tier failed to build or its breaker is open (`src/devops_cli/valkey/tiered.py:156-157`), which is the rule that `docs/TELEMETRY.md:261` states.

- [x] 2.1 Add the failing test `test_a_process_with_no_shared_tier_counts_source` to `tests/roadmap/stores/test_brain_issues.py`, in the shape of `test_no_visibility_read_while_the_shared_tier_does_not_answer` at lines 198-218: with `install_shared_cache_tier(None)` in force and `reset_shared_cache_tier()` in a `finally`, `cached_issue(REPO, 6013, is_private=is_private)` and `remember_issue(REPO, _entry(REPO), is_private=is_private)` return `None` with no visibility read, `_reads(otlp)` is `{("issue", "source"): 1.0}` and `_writes(otlp)` is `{("issue", "skipped"): 1.0}`. Run it and confirm that it fails on `{("issue", "fallback"): 1.0}` before the next task.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_brain_issues.py -k no_shared_tier`
- [x] 2.2 Add `shared_tier_down() -> bool` to `src/devops_cli/valkey/tiered.py`: it returns `shared_cache_tier_failed()` when `shared_cache_tier()` gives None, and `tier.is_open` otherwise. Call it in `TieredMapping.__getitem__` at line 156 in place of the expression that holds `down` today, so both callers read one rule.
- [x] 2.3 Call `shared_tier_down()` in `brain_issues._refusal` at `src/devops_cli/roadmap/stores/brain_issues.py:341-342`: the read result is `BrainRead.FALLBACK` when it is true and `BrainRead.SOURCE` when it is false, and the write result stays `BrainWrite.SKIPPED`. Keep the `_tier_answers()` call in front, so a process that holds no shared tier still sends no GitHub visibility read. Update the docstring of `_refusal` at lines 308-314 and of the module where it says that a read counts `fallback` while the tier does not answer, so it names `source` for a process that holds no shared tier.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_brain_issues.py`
- [x] 2.4 Run the tests of the two packages that the change touches. No test asserts `fallback` for a process that holds no shared tier.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores tests/valkey`

## 3. Pin what the alert counts

Kind: data. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/project_brain_tests.yaml`.

The alert rule stays as it is (`design.md`, "Decision 4"). Two cases in the fixture of group `project-brain` record what the rule counts.

- [x] 3.1 Add two cases to `tests/fixtures/prometheus_rules/project_brain_tests.yaml` in group `project-brain`, beside the `BrainValkeyFallback` case at line 148: the case `a store whose reads miss fires no BrainValkeyFallback`, whose hour holds a `result="shared"` series and a `result="source"` series above 10% of the reads of the store `issue`, with `exp_alerts: []`; and the case `a fallback share above 10 percent for 10 minutes fires no BrainValkeyFallback`, whose `result="fallback"` series starts 10 minutes before `eval_time`, with `exp_alerts: []`. Keep each case within the 1000 rounds that the fixture allows and change no existing case.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 4. Integration checks

Kind: other. Reads: the files that this change changes. Changes: none.

- [x] 4.1 Run the targeted tests, the manifest hooks, the repository lint target and the strict OpenSpec validation, and confirm that every check passes with no finding on the files of the change.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_brain_issues.py tests/valkey/test_tiered.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11012-warning-alert-brainvalkeyfallback --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11012-warning-alert-brainvalkeyfallback` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and Argo CD syncs WorkflowTemplates `roadmap-sweep` and `roadmap-metrics` in namespace `devops`, wait for one run of CronWorkflow `devops/roadmap-sweep` (`*/5 * * * *`) and run `uv run devops prometheus query 'sum by (result) (increase(devops_cli_brain_reads_total{job=~"roadmap-sweep.*",store="issue"}[1h]))'` and `uv run devops prometheus query 'devops_cli_valkey_cache_errors_total{job=~"roadmap-sweep.*",error="auth"}'`, then post in one comment on #11012 the series each query returns: no series with `result="fallback"` for the first, and no series for the second.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
