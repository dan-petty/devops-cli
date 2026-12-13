# Design

## Context

- `devops grafana dashboards lint` loads each dashboard file into the typed schema (`src/devops_cli/grafana/linter.py:778`) and runs `lint_dashboard` (`:750`): the identity, panel id, layout and target checks, then `_check_structure` and `_check_design` for a dashboard that is not an upstream copy, then `_check_datasources`. `_check_design` calls `_check_panel_design` (`:672`), which returns before the color and override checks when a panel has no `field_config`.
- The panel schema has no `noValue`: `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`) holds `color`, `custom`, `mappings`, `thresholds` and `unit`. Grafana writes the key as a string, for example `"noValue": "0"`.
- A warning keeps exit 0: the command raises exit 1 only on an error (`src/devops_cli/commands/grafana.py:454`) and prints the summary line `Linted {dashboards} dashboard(s), {panels} panel(s): {errors} error(s), {warnings} warning(s).` (`src/devops_cli/lang/en/messages.py:2534`).
- The seven dashboards pass today: `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).` A probe of the plan run, with `selectors()` and `has_identifier()` of `src/devops_cli/prometheus/promql.py`, counts 31 `stat`, `barchart` and `bargauge` panels that apply `increase()` or `rate()` to a `_total` metric, 6 `table` panels (1 of them on a counter) and 6 panels whose target selects a metric that `dan-petty/homelab#293` blocks.
- The plan run has no live Prometheus. The measurement of 2026-12-12 in #9527 is the only evidence of which panels are empty.

## Goals / Non-Goals

**Goals:**

- The lint reads the text that a panel shows when its query returns no series, and asks for one on a counter panel.
- Each panel that one of the four causes of #9527 names states its empty case, or names the open issue that blocks it in its description. A panel whose series #9647 now writes needs neither.
- The seven dashboards and a generated service dashboard pass the lint with 0 warnings.

**Non-Goals:**

- Write the six `devops_cli:job_*` recording rules. `dan-petty/homelab#293` owns them. #9153 is closed and #9647 started the series that a task start can write, so the change does not write the three event counters of cause 1 either: a counter has no series before its first event, and the text of the panel covers that case.
- Drop the label filters of the two panels of #9228. #9708 does that and closes #9228.
- Set a `noValue` on every panel of the seven dashboards. The change covers the panels of the causes, not all 161 panels.
- A lint rule for a `timeseries` panel. The refine block of the issue keeps the rule to the panels that show one value.
- Move the lint messages into `src/devops_cli/lang/en/`. The other panel warnings are inline English in `linter.py` (`:666`).

## Decisions

### The rules extend `devops grafana dashboards lint`

The command already walks the dashboard tree, reads the PromQL text and prints a warning per panel. The rule hooks into `_check_panel_design` (`src/devops_cli/grafana/linter.py:672`), so it skips an upstream copy as the other design rules do.

- Rejected: adopt `grafana/dashboard-linter`. Its rules read the dashboard JSON and set no `noValue` and read no query text, so the empty-case rule would be new code in a new tool with a new dependency. The `alternatives` block of the issue body records `partly` for it.
- Rejected: a new `devops grafana dashboards empty-case` command. A second command would repeat the discovery, the parse and the summary line of the lint.

### The counter rule covers the three panels that show one value, and the table has its own text

The rule reads a `stat`, `barchart` or `bargauge` panel whose target applies `increase()` or `rate()` to a metric name that ends in `_total`. The `table` panel has the same reader with the fixed text `No events in range`.

- Evidence: the dashboards use all three panel types for one value, and the cause-4 panel `Failures: implement failures by class in the range` is a `bargauge` with `increase()` (`k8s/devops/dashboards/roadmap-service-telemetry.json`, panel 47).
- Rejected: `stat` and `barchart` only. The `bargauge` panels of implement failures, Qdrant retries and the findings would stay blank.
- Rejected: every panel type. A `timeseries` panel shows a trend, and a rule over it would flag every rate panel of the seven dashboards.

### The text names the unit that no series measured

A count shows `0`. A share shows a text that names the denominator that no series measured, because a share with no denominator is not 0. A table and a time series show `No events in range`.

| File | Panel | `noValue` |
| --- | --- | --- |
| `ai-spend.json` | 2, 3, 4, 5, 12, 16, 17, 18 | `0` |
| `ai-spend.json` | 24 `devops-cli coverage of gateway spend` | `No gateway spend in range` |
| `devops-ai-rag.json` | 6, 7, 9, 11, 14, 16, 34 | `0` |
| `devops-ai-rag.json` | 3, 4, 35 (table) | `No events in range` |
| `devops-cli.json` | 2, 68 | `0` |
| `devops-cli.json` | 11, 18, 24 (table) | `No events in range` |
| `project-brain.json` | 5 `Valkey fallback share` | `No reads in range` |
| `project-brain.json` | 10 `Entries changed by task and kind`, 22 `Keys removed and maintenance entry changes` (time series) | `No events in range` |
| `roadmap-pipeline.json` | 5, 7, 11 | `0` |
| `roadmap-pipeline.json` | 4 `Implement success by class` | `No implement rounds in range` |
| `roadmap-pipeline.json` | 6 `Tokens per delivered item` | `No delivered items in range` |
| `roadmap-pipeline.json` | 12 `Steward useful share` | `No measured answers in range` |
| `roadmap-service-telemetry.json` | 37, 47, 70, 71, 80, 902, 913, 914 | `0` |
| `roadmap-service-telemetry.json` | 54 `Retry: retry after duration by class in the range` | `No retries in range` |
| `roadmap-service-telemetry.json` | 915 `Outcomes: soft-cap extension success share (7 d)` | `No soft-cap decisions in range` |
| `roadmap-service-telemetry.json` | 46, 60, 61, 76, 77 (time series) | `No events in range` |

That is 28 `0`, 7 texts, 6 tables and 7 time series, 48 panels in all. Panel 3 `Undurable entries` of `project-brain.json` is not in the table: #9647 starts its series at 0, so it shows data from the start of the process.

- The 4 bar panels 54, 80, 914 and 915 of `roadmap-service-telemetry.json` do not apply `increase()` or `rate()` to a counter: 54 reads `last_over_time` of a duration, and 80, 914 and 915 count Loki lines. #9527 names them in cause 4 (retry-after by class, the soft-cap and decision panels), so the change sets their text by hand.
- Rejected: `0` on every panel. `Steward useful share` would read 0 % when no answer was measured, and the refine block of the issue rejects that.
- Rejected: `No events in range` on every panel. A count of no events reads better as `0`.
- Rejected: one text for every share. The refine block gives `No measured answers in range` for `Steward useful share`, where the denominator is a measured answer; `Valkey fallback share` measures reads, and the same words would be wrong there.

### The seven time series panels of causes 1 and 4 get the text, and no rule

`46`, `60` and `61` of `roadmap-service-telemetry.json` show webhook deliveries, and `76` and `77` show the decision points. #9527 names both groups in cause 4. Panels `10` and `22` of `project-brain.json` read `devops_cli_brain_entries_changed_total` and `devops_cli_brain_keys_removed_total`, which #9527 names in cause 1 and which have no series before the first event (#9153 is closed and #9647 does not start them). All seven are `timeseries` panels, so the counter rule does not reach them. The change sets `No events in range` on them so that each panel of the cause list states its empty case.

- Rejected: leave them blank. The acceptance of #9527 asks that each of the 36 panels states its case, and the two groups are in the cause list.
- Rejected: a rule over a `timeseries` panel. The refine block of the issue rejects it.

### The blocked-panel table is a constant of the linter

`_BLOCKED_PANEL_ISSUES` in `src/devops_cli/grafana/linter.py` maps a metric name to the issue text: `dan-petty/homelab#293` for `devops_cli:job_point_grade:grade7d`, `devops_cli:job_success_ratio:ratio7d`, `devops_cli:job_attempts:sum7d`, `devops_cli:job_first_pass_ratio:ratio7d`, `devops_cli:job_infra_share:ratio7d` and `devops_cli:job_tokens_per_success:ratio7d`. The rule reads the metric of each selector with `selectors()`, which reads a recording-rule name as one metric.

The six recording rules have no series at all, so each selector of them is blocked.

- Rejected: a separate JSON file. It adds a second file to keep in step with the rule, and the list is a closed set of 6 names.
- Rejected: a panel tag. A tag is not visible in the panel, and the description is where a reader looks.

### A generated service dashboard states its empty case too

Four stat tiles of a generated dashboard read a counter, so the new rule flags a generated dashboard: the SLI, the error budget, the burn rate and the headroom tile of the CPU resource. `_capacity` (`src/devops_cli/grafana/service_dashboard.py:866`) builds one headroom tile for each resource of `spec.saturation`, and the default is `("memory", "cpu")`. Only the CPU use query applies `rate()` to a `_total` metric (`_RESOURCES["cpu"].use`); the memory use query reads a gauge. So the text follows the resource: the CPU headroom tile gets `No CPU usage in range` (`f"No {found.name} usage in range"`), and the memory headroom tile gets no text. The tile record holds the text and the builder calls `.no_value(...)` of the Grafana Foundation SDK on the tile that has one.

- Rejected: leave the generator. Each generated service dashboard would carry 4 warnings in `devops grafana dashboards lint`, and `devops grafana dashboards generate` would write a blank tile.

### Build after #9708

#9708 ("Closes #9228", open and ready) removes the `repo` matcher from the two panels of `project-metrics.json` that read `devops_cli_upstream_service_status`, and it edits `src/devops_cli/grafana/linter.py`, `k8s/README.md`, `k8s/devops/dashboards/roadmap-service-telemetry.json` and `tests/grafana/test_grafana_dashboards.py`, the files that this change edits too. So this change builds after #9708 merges, on one set of files at a time. After #9708, no panel of the tree reads a series that #9228 blocks, and the table holds no entry for #9228.

- Rejected: a `_BLOCKED_PANEL_LABELS` table and an entry for #9228. After #9708 the rule would never fire on the tree, and a description that says "the query filters on a label that the series does not have" would be false.
- Rejected: build before #9708. The two changes would conflict on the 4 shared files.

### The tests are three dashboard fixtures and one test module

`tests/fixtures/dashboards/counter_without_no_value/dashboard.json`, `.../counter_table_without_no_value/dashboard.json` and `.../blocked_panel_without_issue/dashboard.json` each hold one complete dashboard that passes every other rule, so the only warning of the file is the one under test. `tests/grafana/test_dashboards_no_value.py` runs the command with `--json` on each folder and asserts exit 0 and the `panel` and `message` of the warning in the parsed `issues`. A test never reads the table text: the default table wraps at 80 columns, so a title of 4 words or a metric name does not stay in one piece.

- Each fixture carries a description, the `dan-petty/devops-cli` tag, a `dashboards` link by that tag, `utc` and `refresh` `1m`, because `_check_structure` (`src/devops_cli/grafana/linter.py:719`) warns on a file that lacks one of them.
- Rejected: build the payloads in the test only. The command is what the issue and the spec name, and a committed file is what a person reads to see the rule.

## Risks / Trade-offs

- The set of panels is by rule, not by measurement. The plan run has no live Prometheus, so a panel of the issue's table that none of the four causes names keeps Grafana's "No data" text. Acceptance 1 of #9527 ("each of the 36 panels") is met only for the panels of the four causes. #9727 is the follow-up issue that runs the 154 queries through the Grafana query API, as #9527 did, and sets `noValue` or names a blocking issue on each panel that is still empty. Panels 6, 7, 12, 13, 14, 15, 19, 21, 23 and 25 of `project-brain.json` are `timeseries` counter panels that none of the four causes names; #9727 measures them. The causes name 48 panels and 6 blocked panels; the issue measures 36 empty panels. `project-brain.json` is the file where the two sets do not meet: the issue measures 9 empty panels and the causes reach 3 of them (panels 10 and 22 for the text of an event counter, and panel 5 for the counter rule). Panel 3 has a series since #9647.
- The 48 panels include panels that show data today. A `noValue` shows only when the query returns no series, so the text costs nothing on a panel that has data, but the diff is larger than the 36 panels of the issue.
- The issue says 5 panels depend on #9153, and #9153 is closed. #9647 gave the undurable gauge a start value, so the text and the lint rule cover only the three event counters of cause 1 (panels 10 and 22 of `project-brain.json`, panel 12 of `roadmap-pipeline.json`).
- The new rule reads `increase()` or `rate()` as a word of the query. A query that names such a function in a label value would be read as a counter query; no dashboard of the tree does that today.
- The fixtures are extra committed JSON. The `check-json` and end-of-file hooks apply to them like any other file.
