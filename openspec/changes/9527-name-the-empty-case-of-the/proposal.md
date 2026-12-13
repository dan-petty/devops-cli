# Proposal: #9527

## Why

36 of the 154 queried panels of the seven dashboards in `k8s/devops/dashboards/` showed "No data" in every query on the live Prometheus of 2026-12-12 (#9527). A blank panel does not tell a reader whether the series is missing, a label is wrong, or no event happened. No panel of the seven dashboards states what it shows when its query returns no series: `grep -rn '"noValue"' k8s/devops/dashboards/` finds nothing, and `FieldDefaults` of the panel schema reads no such key (`src/devops_cli/grafana/schema.py:99-106`). So `devops grafana dashboards lint` cannot ask for one, and a new panel reaches Grafana blank.

## What Changes

- `FieldDefaults` in `src/devops_cli/grafana/schema.py` reads `fieldConfig.defaults.noValue` as the optional string field `no_value`, so a panel can state what it shows when its query returns no series.
- `devops grafana dashboards lint` gains three warning rules over a dashboard that is not an upstream copy:
  - a `stat`, `barchart` or `bargauge` panel whose target applies `increase()` or `rate()` to a metric name that ends in `_total` leaves `fieldConfig.defaults.noValue` unset or empty;
  - a `table` panel of that kind sets a `noValue` other than `No events in range`;
  - a panel whose target selects a metric of the blocked-panel table of `src/devops_cli/grafana/linter.py` does not name the issue that the table gives in its description. The table maps `devops_cli_brain_undurable_entries`, `devops_cli_brain_entries_changed_total`, `devops_cli_brain_keys_removed_total` and `devops_cli_roadmap_resolve_useful_total` to `#9153`, the six `devops_cli:job_*` recording rules to `dan-petty/homelab#293`, and `devops_cli_upstream_service_status` to `#9228`.
- The seven dashboards state the empty case of 46 panels. `0` on the 28 panels that show a count, a text that names the missing measurement on the 6 panels that show a share (`No measured answers in range` on `Steward useful share`) and `No retries in range` on the retry-after panel, and `No events in range` on the 6 tables and the 5 time series panels that the issue names. 12 panels name the issue that blocks them in the description: 4 of `#9153`, 6 of `dan-petty/homelab#293` and 2 of `#9228`.
- `devops_cli.grafana.service_dashboard` sets the same text on the four stat tiles of a generated service dashboard that read a counter, so the new rule holds for a generated dashboard too.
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
- `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-brain.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`.
- `tests/grafana/test_dashboards_no_value.py` (new), `tests/fixtures/dashboards/counter_without_no_value/dashboard.json` (new), `tests/fixtures/dashboards/counter_table_without_no_value/dashboard.json` (new), `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json` (new), `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_service_dashboard.py`.
- `k8s/README.md`, `docs/DESIGN.md`.
- No dependency, no command option and no service change. No metric is added: the change does not write the absent series or the recording rules of #9153, `dan-petty/homelab#293` and #9228.

## Feasibility

Confirmed in this checkout of `devops-cli` 0.340.7 on 2026-12-13:

- `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).` The tree passes today, so the new rules have a clean base and a warning is a new finding.
- `grep -rn '"noValue"' k8s/devops/dashboards/` finds nothing, and `grep -rn 'noValue\|no_value' src/devops_cli/grafana/` finds nothing. The field is new to both the schema and the dashboards.
- `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`) holds `color`, `custom`, `mappings`, `thresholds` and `unit`. The model ignores `noValue` today, so the lint would read `None` for every panel.
- A probe of the plan run over the seven files, with `selectors()` and `has_identifier()` of `src/devops_cli/prometheus/promql.py`, counts 31 `stat`, `barchart` and `bargauge` panels that apply `increase()` or `rate()` to a `_total` metric: `ai-spend.json` 9, `devops-ai-rag.json` 7, `devops-cli.json` 2, `project-brain.json` 1, `roadmap-pipeline.json` 6, `roadmap-service-telemetry.json` 6. It counts 6 `table` panels and 1 of them applies `increase()` to `devops_cli_command_total` (panel 11 of `devops-cli.json`). It counts 12 panels whose query selects a blocked metric: `project-brain.json` 3, `project-metrics.json` 2, `roadmap-pipeline.json` 1, `roadmap-service-telemetry.json` 6.
- The issue names 4 causes and 36 panels. The probe finds 4 panels that read the four absent series of cause 1: panels 3 (`:144`), 10 (`:485`) and 22 (`:1028` and `:1037`) of `project-brain.json`, and panel 12 (`:2055`) of `roadmap-pipeline.json`. The issue says 5. The plan covers the set of the causes, not the set of the issue's per-dashboard counts: the plan run has no live Prometheus, so it cannot measure which panels are empty. The count of 4 is from the probe above.
- The six `Job grade` panels read `devops_cli:job_*` recording rules (panels 903 to 908 at `roadmap-service-telemetry.json:3960-4292`), and `selectors()` reads such a name as one metric, so the blocked-panel rule finds it.
- `devops grafana dashboards lint` exits 1 only on an error (`src/devops_cli/commands/grafana.py:453`), so a warning keeps exit 0 and the issue's "0 warnings" line is the acceptance, not the exit code.
- A generated service dashboard holds 4 `stat` panels that the counter rule finds: the SLI, the error budget, the burn rate and the headroom tiles of `_tile` (`src/devops_cli/grafana/service_dashboard.py:525-550`). The change sets their text, so the rule holds for a generated dashboard too.

## Existing Tool Considered

`grafana/dashboard-linter` (https://github.com/grafana/dashboard-linter, Apache-2.0, last activity 2026-12-11, maintained) is the tool of the `alternatives` block of the issue body, which gives `Alternatives check of 2026-12-12: partly.` The block names what the tool lacks: it sets no `noValue` and reads no query result, so it covers a required description or a panel rule of the dashboard JSON but not the empty case of a panel.

The change builds the three rules into the existing `devops grafana dashboards lint` command instead, and this is its written cost: about 2,000 tokens and 1 hour of agent work to write, test and keep the rules, which the `refine` block of the issue records. The rules reuse the existing dashboard discovery, the existing PromQL selector reader (`selectors()` and `has_identifier()`) and the existing warning format. No internal code is deleted.
