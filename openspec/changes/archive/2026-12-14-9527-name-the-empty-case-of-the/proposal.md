# Proposal: #9527

## Why

36 of the 154 queried panels of the seven dashboards in `k8s/devops/dashboards/` showed "No data" in every query on the live Prometheus of 2026-12-12 (#9527). A blank panel does not tell a reader whether the series is missing, a label is wrong, or no event happened. No panel of the seven dashboards states what it shows when its query returns no series: `grep -rn '"noValue"' k8s/devops/dashboards/` finds nothing, and `FieldDefaults` of the panel schema reads no such key (`src/devops_cli/grafana/schema.py:99-106`). So `devops grafana dashboards lint` cannot ask for one, and a new panel reaches Grafana blank.

## What Changes

- `FieldDefaults` in `src/devops_cli/grafana/schema.py` reads `fieldConfig.defaults.noValue` as the optional string field `no_value`, so a panel can state what it shows when its query returns no series.
- `devops grafana dashboards lint` gains three warning rules over a dashboard that is not an upstream copy:
  - a `stat`, `barchart` or `bargauge` panel whose target applies `increase()` or `rate()` to a metric name that ends in `_total` leaves `fieldConfig.defaults.noValue` unset or empty;
  - a `table` panel of that kind sets a `noValue` other than `No events in range`;
  - a panel whose target selects a metric of the blocked-panel table of `src/devops_cli/grafana/linter.py` does not name the issue that the table gives in its description. The table maps the six `devops_cli:job_*` recording rules to `dan-petty/homelab#293`. It holds no entry for #9228, because #9708 ("Closes #9228") removes the `repo` matcher from the two panels that it blocks, and none for #9153, because #9153 is closed and its fix (#9647) is live.
- The seven dashboards state the empty case of 48 panels. `0` on the 28 panels that show a count, a text that names the missing measurement on the 6 panels that show a share (`No measured answers in range` on `Steward useful share`) and `No retries in range` on the retry-after panel, and `No events in range` on the 6 tables and the 7 time series panels that the issue names. 6 panels name `dan-petty/homelab#293` in the description.
- `devops_cli.grafana.service_dashboard` sets the same text on the four stat tiles of a generated service dashboard that read a counter (the SLI, the error budget, the burn rate and the headroom tile of the CPU resource; the memory headroom tile reads a gauge and gets none), so the new rule holds for a generated dashboard too.
- The Dashboards section of `k8s/README.md` (`:309-318`) states the three rules, and the Grafana row of `docs/DESIGN.md` (`:259`) states that a panel names its empty case.
- The change deletes no code. The message of a command, a dashboard JSON and a generated dashboard are behavior that a consumer observes, so the change carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None. The three rules extend `grafana-dashboard-lint`, the tile texts extend `service-dashboard-template`, and the seven dashboards stay under the requirement of `grafana-dashboard-lint` that they lint clean.

### Modified Capabilities

- `grafana-dashboard-lint`: new requirements hold the `noValue` field of the panel schema, the counter rule of the stat and bar panels, the no-events text of the table panels, the blocked-panel rule, and the seven dashboards passing every empty-case rule.
- `service-dashboard-template`: a new requirement holds the empty-case text of the four stat tiles that read a counter.

## Impact

- `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/service_dashboard.py`.
- `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-brain.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`.
- `tests/grafana/test_dashboards_no_value.py` (new), `tests/fixtures/dashboards/counter_without_no_value/dashboard.json` (new), `tests/fixtures/dashboards/counter_table_without_no_value/dashboard.json` (new), `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json` (new), `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_service_dashboard.py`.
- `k8s/README.md`, `docs/DESIGN.md`.
- No dependency, no command option and no service change. No metric is added: the change does not write the recording rules of `dan-petty/homelab#293`. Order: build this change after #9708 merges. #9708 edits `linter.py`, `k8s/README.md`, `roadmap-service-telemetry.json` and `tests/grafana/test_grafana_dashboards.py` too, and it removes the `repo` matcher of panels 22 and 23 of `project-metrics.json`, so this change leaves that file as it is. #9647 closed #9153 and primed the brain series that a task start can write; the event counters of cause 1 get a `noValue` text instead.
- The dashboards of `k8s/monitoring/dashboards` in `dan-petty/homelab` stay outside this change. The rule finds 13 warnings there, in 4 dashboards that are not upstream copies. `dan-petty/homelab#1413` clears all 13 after the release of this change: it regenerates the 2 generated service dashboards (`devops-sre-service.json` and `devops-roadmap-service.json`, 8 panels) and it sets `noValue` on the 5 stat panels of the 2 hand-written dashboards (`ingress-tunnel.json` panels 9, 10 and 11, `system-topology.json` panels 3 and 5). Panel 16 of `system-topology.json` reads `devops_cli_upstream_service_status` with no `repo` matcher; the blocked-panel rule skips it, so it is not in the 13.

## Feasibility

Confirmed in this checkout of `devops-cli` 0.341.1 on 2026-12-13:

- `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).` The tree passes today, so the new rules have a clean base and a warning is a new finding.
- `grep -rn '"noValue"' k8s/devops/dashboards/` finds nothing, and `grep -rn 'noValue\|no_value' src/devops_cli/grafana/` finds nothing. The field is new to both the schema and the dashboards.
- `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`) holds `color`, `custom`, `mappings`, `thresholds` and `unit`. The model ignores `noValue` today, so the lint would read `None` for every panel.
- A probe of the plan run over the seven files, with `selectors()` and `has_identifier()` of `src/devops_cli/prometheus/promql.py`, counts 31 `stat`, `barchart` and `bargauge` panels that apply `increase()` or `rate()` to a `_total` metric: `ai-spend.json` 9, `devops-ai-rag.json` 7, `devops-cli.json` 2, `project-brain.json` 1, `roadmap-pipeline.json` 6, `roadmap-service-telemetry.json` 6. It counts 6 `table` panels and 1 of them applies `increase()` to `devops_cli_command_total` (panel 11 of `devops-cli.json`). It counts 6 panels whose query selects a blocked metric, all in `roadmap-service-telemetry.json`. The 2 panels of `project-metrics.json` that read `devops_cli_upstream_service_status` with a `repo` matcher are not blocked metrics here: #9708 removes the matcher, and the pull request of #9708 shows the diff (`git diff origin/main...origin/pr9708 -- k8s/devops/dashboards/project-metrics.json`). A re-run of the probe on main of 2026-12-13 (0.341.1) gives the same counts.
- The issue names 4 causes and 36 panels. Cause 1 says that 5 panels wait on #9153, but #9153 is closed as completed and #9647 is live (release comment of 2026-12-13 06:29 UTC). #9647 starts only `devops_cli_brain_undurable_entries` (at 0 for its repository) and the task series, so panel 3 of `project-brain.json` has a series now and needs no text. The three other series have no start value: `devops_cli_brain_entries_changed_total` (panel 10 and panel 22 of `project-brain.json`), `devops_cli_brain_keys_removed_total` (panel 22) and `devops_cli_roadmap_resolve_useful_total` (panel 12 of `roadmap-pipeline.json`) get a series at the first event (`src/devops_cli/roadmap/brain_audit.py:221` and `:307`, `src/devops_cli/roadmap/resolve_measure.py:180`). So an `increase()` of each returns no series before that event, and no open issue blocks them. They get a `noValue` text, like the other counter panels. Panel 12 is already in the list of shares; panels 10 and 22 are `timeseries` panels, so the change sets their text by hand. The plan covers the set of the causes, not the set of the issue's per-dashboard counts, and #9727 carries the measurement of the other panels: the plan run has no live Prometheus, so it cannot measure which panels are empty.
- The six `Job grade` panels read `devops_cli:job_*` recording rules (panels 903 to 908 at `roadmap-service-telemetry.json:3960-4292`), and `selectors()` reads such a name as one metric, so the blocked-panel rule finds it.
- `devops grafana dashboards lint` exits 1 only on an error (`src/devops_cli/commands/grafana.py:454`), so a warning keeps exit 0 and the issue's "0 warnings" line is the acceptance, not the exit code.
- A generated service dashboard holds 4 `stat` panels that the counter rule finds: the SLI, the error budget, the burn rate and the headroom tile of the CPU resource, built by `_tile` (`src/devops_cli/grafana/service_dashboard.py:524-549`). The memory headroom tile reads a gauge and gets no text. The change sets their text, so the rule holds for a generated dashboard too.

## Existing Tool Considered

`grafana/dashboard-linter` (https://github.com/grafana/dashboard-linter, Apache-2.0, last activity 2026-12-11, maintained) is the tool of the `alternatives` block of the issue body, which gives `Alternatives check of 2026-12-12: partly.` The block names what the tool lacks: it sets no `noValue` and reads no query result, so it covers a required description or a panel rule of the dashboard JSON but not the empty case of a panel.

The change builds the three rules into the existing `devops grafana dashboards lint` command instead, and this is its written cost: about 2,000 tokens and 1 hour of agent work to write, test and keep the rules, which the `refine` block of the issue records. The rules reuse the existing dashboard discovery, the existing PromQL selector reader (`selectors()` and `has_identifier()`) and the existing warning format. No internal code is deleted.
