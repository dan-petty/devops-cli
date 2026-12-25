# Proposal

## Why

Issue #11326 reports that the alert `RagIngestBehind` fires before its own limit of 360 seconds and names no repository. The rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:812-821` reads `devops_cli_rag_ingest_last_success_timestamp_seconds` with an instant selector in its first part and with `absent(...)` in its second part. Prometheus drops a series from an instant query after 5 minutes with no sample, and CronWorkflow `rag-ingest` runs each 3 minutes (`k8s/devops/cronworkflow-rag-ingest.yaml:10-11`), so the `absent()` branch fires as soon as one run reports no success, and its alert has no `repo` label. Measured on 2026-12-24 over 12 hours, the alert fired about 50 minutes, each time with no `repo` label; in 18 of those minutes the last success was at most 360 seconds old.

## What Changes

- Read the freshness series with `last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h])` in both parts of the `RagIngestBehind` expression. The first part then finds the late repository by its `repo` label also when the series is stale, and `absent()` fires only when the last hour holds no sample.
- Change the description of the alert: the branch with no `repo` label says that Prometheus has no sample of the series in the last hour, instead of no series.
- Add promtool cases to `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`: a stale series whose last success is 330 seconds old does not fire; a stale series whose last success is 700 seconds old fires with the `repo` label; a series whose samples are all older than one hour fires with no `repo` label; no series fires with no `repo` label.
- Update the `RagIngestBehind` row of `k8s/README.md` to say that the rule reads the series over the last hour.

This change carries a spec delta because an alert rule is a manifest whose firing, labels and annotations a reader observes; the `rag-ingest` capability states that behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-ingest`: `RagIngestBehind` reads its series over a one-hour lookback in both parts, keeps the `repo` label of a late repository whose series is stale, and says that the last hour holds no sample of the series when it has no `repo` label.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the expression, the comment above the group and the description of `RagIngestBehind` (`:807-821`).
- `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`: the promtool cases and their header comment.
- `k8s/README.md`: the `RagIngestBehind` row of the Alerting table (`:317`).
- No new dependency, no file under `src/`, no deleted internal code. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise is confirmed against the repository on 2026-12-25. `k8s/devops/monitoring/prometheus-rules-values.yaml:813-815` reads the series with an instant selector and with `absent(...)`, with `for: 0m` at `:816`. CronWorkflow `rag-ingest` runs on `*/3 * * * *` (`k8s/devops/cronworkflow-rag-ingest.yaml:10-11`), so its samples stay 3 minutes apart. `promtool, version 3.17.0` ran the current group with a scratch case file: with a series whose last sample is stale and whose last success is 330 seconds before the evaluation, the rule fires with labels `severity="warning"` and the description "Prometheus has no series devops_cli_rag_ingest_last_success_timestamp_seconds, ..."; with a stale series whose last success is 700 seconds old, it fires with no `repo` label and the same description. Both cases pass when the expression reads `last_over_time(...[1h])` in both parts, so the fault is in the expression of the rule.

## Existing Tool Considered

`promtool check rules` and `promtool test rules` of the Prometheus stack already validate these rules and run their unit cases; `tests/prometheus/test_k8s_monitoring_alerting.py:817` runs both over the product rules and each fixture, and `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` passed 98 tests on 2026-12-25. No open tool rewrites this project-specific alert, and the alternatives check of 2026-12-24 in #11326 records the verdict `none`. The change builds no code and deletes no internal code.
