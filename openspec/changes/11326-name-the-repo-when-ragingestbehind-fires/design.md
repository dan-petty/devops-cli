# Design

## Context

The alert group `rag-ingest` of `k8s/devops/monitoring/prometheus-rules-values.yaml:807-821` holds one rule. Its expression reads the freshness gauge twice: `time() - max by (repo) (devops_cli_rag_ingest_last_success_timestamp_seconds) > 360` and `or absent(devops_cli_rag_ingest_last_success_timestamp_seconds)`. Both parts use an instant selector, and Prometheus removes a series from an instant query after 5 minutes with no sample. CronWorkflow `rag-ingest` runs on `*/3 * * * *` (`k8s/devops/cronworkflow-rag-ingest.yaml:10-11`), so a series of a repository that reports no success is stale 3 to 5 minutes after its last sample. The rule then falls to the `absent()` part, which gives one series with no `repo` label. See `proposal.md` for the motivation.

## Goals / Non-Goals

**Goals:**

- A repository whose last success is at most 360 seconds old does not fire `RagIngestBehind`.
- A repository whose last success is older than 360 seconds fires `RagIngestBehind` with its `repo` label, also when its series is stale.
- The alert fires with no `repo` label only when the last hour holds no sample of the series.
- Promtool cases in `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml` prove each of these.

**Non-Goals:**

- Change `for: 0m`, the severity, the summary or the `do this` step.
- Change the emit frequency of the gauge or the CronWorkflow schedule.
- Name a repository that has reported no success for over an hour.

## Decisions

### Read the series with `last_over_time(...[1h])` in both parts of the expression

`last_over_time` reads the range vector over the lookback and gives its last sample, so a stale series still answers. The expression becomes:

```
time() - max by (repo) (last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h])) > 360
or absent(last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h]))
```

`promtool, version 3.17.0` accepts the changed rule file (`promtool check rules` prints `SUCCESS: 1 rules found`) and passes the three acceptance cases in a scratch case file: a stale series whose last success is 330 seconds before the evaluation gives `exp_alerts: []`; a stale series whose last success is 700 seconds old gives the labels `repo="example/devops-cli"` and `severity="warning"`; no series gives the labels `severity="warning"` alone. The same three cases fail on the current expression: the 330-second case and the 700-second case both give `severity="warning"` with no `repo` label and the description "Prometheus has no series devops_cli_rag_ingest_last_success_timestamp_seconds, ...".

### Use a one-hour window

The window holds three numbers: the limit of 360 seconds (`k8s/devops/monitoring/prometheus-rules-values.yaml:814`), the 5-minute staleness mark of Prometheus, and the longest late ingestion measured in the issue, 807 seconds. One hour (3,600 s) is 10 times the limit and 4.5 times the measured maximum, so a series that goes stale between two runs keeps its `repo` label. A longer window would keep the `repo` label of a repository that stopped reporting for longer; a scratch promtool case shows that a series whose samples are all older than one hour fires the `absent()` part with no `repo` label.

### Keep `for: 0m`

The issue measured 32 of the 50 alert minutes as a real lateness, up to 807 seconds. A longer `for` would delay those minutes and still name no repository. `for` stays `0m` (`k8s/devops/monitoring/prometheus-rules-values.yaml:816`).

### Say "no sample in the last hour" in the branch with no `repo` label

With the lookback, `absent(...)` is true when Prometheus has no sample in the hour, which covers both a missing series and a series whose samples are all older than an hour. The scratch case with samples only older than one hour fires that branch. The description that says "Prometheus has no series" would then be false, so it says "Prometheus has no sample of devops_cli_rag_ingest_last_success_timestamp_seconds in the last hour, so no RAG ingestion run reported a success". The branch with a `repo` label keeps its text, which is still true.

### Keep the cases in the one fixture file at the 1-minute interval

`tests/fixtures/prometheus_rules/rag_ingest_tests.yaml:9` sets `evaluation_interval: 1m` and is the one file that `RAG_INGEST_RULE_TESTS` (`tests/prometheus/test_k8s_monitoring_alerting.py:135`) names for the group `rag-ingest`. The new cases end at 20 minutes and 70 minutes, at most 70 rounds, under `MAX_PROMTOOL_ROUNDS = 1_000` (`tests/prometheus/test_k8s_monitoring_alerting.py:280`), so no second fixture file is needed.

## Rejected alternatives

- **Put `last_over_time` in the first part only.** The `absent(...)` part still sees the stale series after 5 minutes and fires with no `repo` label. The scratch run of the current expression shows that outcome at 330 seconds and at 700 seconds.
- **Raise `for` instead of the lookback.** A longer `for` hides the false minutes but names no repository, and the issue names this alternative. The expression would still give one series with no `repo` label.
- **Sample the gauge more often than each 5 minutes.** The gauge comes from the ingest runs of CronWorkflow `rag-ingest`, which runs each 3 minutes (`k8s/devops/cronworkflow-rag-ingest.yaml:10-11`) and only reports a success when one run succeeds, so the interval of the samples follows the schedule and not the rule.
- **Use a 15-minute window.** 900 seconds is 1.1 times the measured maximum of 807 seconds, so a series that goes stale during one long late ingestion still falls to the `absent()` part.

## Risks / Trade-offs

- A repository that reports no success for over an hour still fires with no `repo` label. The page then names no repository. A reader lists the repositories of `service.repos` and reads `devops_cli_rag_ingest_last_success_timestamp_seconds` with a longer `last_over_time` window on the dashboard. This is outside the scope of #11326.
- A series that stops reporting no longer falls to the `absent()` part after 5 minutes; the `absent()` part fires after the last hour holds no sample. A series that stops reporting therefore keeps its `repo` label, or gives no alert while its last success is under 360 seconds old, for up to one hour instead of 5 minutes. The rule cannot tell such a series from a live one, because the `absent()` part selects no repository.

## Open Questions

None.
