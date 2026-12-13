# Tasks

## 1. Read the empty case of a panel and ask for it on a counter panel

Kind: behavior. Reads: `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/prometheus/promql.py`, `tests/grafana/test_grafana_dashboards.py`. Changes: `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `tests/grafana/test_dashboards_no_value.py` (new), `tests/fixtures/dashboards/counter_without_no_value/dashboard.json` (new), `tests/fixtures/dashboards/counter_table_without_no_value/dashboard.json` (new).

- [ ] 1.1 Write the fixture `tests/fixtures/dashboards/counter_without_no_value/dashboard.json`: one dashboard with a description, the tags `["dan-petty/devops-cli", "telemetry"]`, one `dashboards` link by the tag `dan-petty/devops-cli`, `timezone` `utc`, `refresh` `1m` and one `stat` panel, id 1, title `Commands in the range`, with a description, the unit `short`, the color `text` and the query `increase(devops_cli_command_total[5m])`, and no `noValue`. Write `tests/fixtures/dashboards/counter_table_without_no_value/dashboard.json` the same way, with the uid and title of its own and a `table` panel id 1 with the same query. The lint on each folder prints exactly one warning, the one under test, so no other rule fires (`_check_structure`, `src/devops_cli/grafana/linter.py:719`).
- [ ] 1.2 Write `tests/grafana/test_dashboards_no_value.py` with `test_no_value_field_is_read` (a dashboard whose panel holds `"fieldConfig": {"defaults": {"noValue": "0"}}` gives `field_config.defaults.no_value == "0"`, and a panel without the key gives `None`), `test_counter_without_no_value` (`CliRunner` runs `grafana dashboards lint --json tests/fixtures/dashboards/counter_without_no_value/`, exits 0, and the parsed `issues` hold one warning whose `panel` is `Commands in the range` and whose `message` holds `noValue`), `test_counter_with_no_value` (the payload of that fixture with `"noValue": "0"` added gives no warning) and `test_counter_table_without_no_value` (the command with `--json` on the table folder exits 0 and its `issues` hold one warning whose `panel` is the title of the table panel and whose `message` holds `No events in range`). A test reads each warning from the `--json` output (`emit_serialized`) or from the `issues` of `lint_dashboard_files(...)`, never from the table text: the default table wraps at 80 columns, so a panel title of 4 words or a metric name does not stay in one piece in `result.output`.

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py` fails 3 tests: `FieldDefaults` drops the key and the linter has no such rule. `test_counter_with_no_value` passes before the change, because no rule exists and the model ignores the key; it guards 1.4 against a rule that warns on a panel with `noValue`.

- [ ] 1.3 Add the field `no_value: str | None = Field(default=None, alias="noValue")` to `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`).

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k no_value_field` passes.

- [ ] 1.4 Add the two rules to `src/devops_cli/grafana/linter.py` and call them from `_check_panel_design` (`:672`) beside `_check_panel_description`, before the `field_config is None` return. A helper reads the counter metric of a target with `has_identifier(expr, "increase") or has_identifier(expr, "rate")` and the first selector of `selectors(expr)` whose metric ends in `_total`. The first rule warns on a `stat`, `barchart` or `bargauge` panel whose `no_value` is unset or empty, with `f"Panel {panel.title!r} ({panel.type}) counts a counter with no noValue; set fieldConfig.defaults.noValue to 0 or the text of the missing measurement (#9527)"`. The second rule warns on a `table` panel whose `no_value` is not `No events in range`, with `f"Panel {panel.title!r} (table) counts a counter with no noValue; set fieldConfig.defaults.noValue to 'No events in range' (#9527)"`. Read the value as `panel.field_config.defaults.no_value if panel.field_config else None`, so a panel with no `field_config` gets the warning too.

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py` passes 4 tests, and `uv run devops grafana dashboards lint tests/fixtures/dashboards/counter_without_no_value/` prints one warning and exits 0.

## 2. Report a blocked panel that does not name its issue

Kind: behavior. Reads: `src/devops_cli/grafana/linter.py`, `src/devops_cli/prometheus/promql.py`. Changes: `src/devops_cli/grafana/linter.py`, `tests/grafana/test_dashboards_no_value.py`, `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json` (new).

This task covers the 6 `devops_cli:job_*` recording rules of `dan-petty/homelab#293` only. #9708 ("Closes #9228", open and ready) removes the `repo` matcher from panels 22 and 23 of `project-metrics.json`, so after it merges no panel of the tree reads a series that #9228 blocks, and the table holds no entry for #9228. Build this change after #9708 merges: both change `linter.py`, `k8s/README.md`, `roadmap-service-telemetry.json` and `tests/grafana/test_grafana_dashboards.py`, and one change at a time on the same files avoids a conflict.

- [ ] 2.1 Write the fixture `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json`: the same complete dashboard as 1.1, with one `stat` panel id 1, title `Job grade of the example`, unit `short`, the query `devops_cli:job_success_ratio:ratio7d{job="example"}` and a description that does not hold `dan-petty/homelab#293`. Add `test_blocked_panel_without_issue` to `tests/grafana/test_dashboards_no_value.py`: `CliRunner` runs `grafana dashboards lint --json` on that folder, exits 0, and the parsed `issues` hold one warning whose `panel` is `Job grade of the example` and whose `message` holds `dan-petty/homelab#293`. Add `test_blocked_panel_with_issue`: it lints the payload of the fixture with `dan-petty/homelab#293` added to the description of the panel and asserts no warning.

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel` fails 1 test. `test_blocked_panel_with_issue` passes before the change, because no rule exists; it guards 2.3 against a rule that warns on a panel that names its issue.

- [ ] 2.2 Add `test_blocked_panel_issues` to `tests/grafana/test_dashboards_no_value.py`: it reads `_BLOCKED_PANEL_ISSUES` and asserts the 6 entries of the design, each `dan-petty/homelab#293`, for the six `devops_cli:job_*` recording rules.

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_issues` fails 1 test.

- [ ] 2.3 Add the table `_BLOCKED_PANEL_ISSUES: Final[dict[str, str]]` to `src/devops_cli/grafana/linter.py`, next to the panel-type constants (`:31-39`), with the 6 entries of 2.2. Add the rule beside the rules of 1.4: for each target, read each selector with `selectors()`; when the metric of a selector is a key of `_BLOCKED_PANEL_ISSUES` and the description of the panel does not hold the issue text, warn with `f"Panel {panel.title!r} reads {metric}, which {issue} blocks; name {issue} in the panel description (#9527)"`.

  Verification: `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py` passes 7 tests.

## 3. State the empty case of a generated service dashboard

Kind: behavior. Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`. Changes: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`.

- [ ] 3.1 Add `test_stat_tiles_state_their_empty_case` to `tests/grafana/test_service_dashboard.py`: build the dashboard of `_spec(repo="shop")` with `service_dashboard()`, lint it with `lint_dashboard()` and assert no warning (the field `repo` adds the `dashboards` link by the tag of the repository, so the counter rule is the only warning that can remain; the plain `_spec()` already gives that one structure warning, as `test_a_spec_with_a_repository_joins_the_structure_of_its_folder` shows), then assert that each `stat` tile whose query applies `increase()` or `rate()` to a `_total` metric holds a `noValue` text, that the tile `Headroom: CPU under the limit` holds `No CPU usage in range`, and that the tile `Headroom: memory under the limit` holds no `noValue` text.

  Verification: `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k stat_tiles_state_their_empty_case` fails 1 test.

- [ ] 3.2 Add the field `no_value: str = ""` to the `_Tile` record and call `.no_value(tile.no_value)` on the panel of a tile that has one (`src/devops_cli/grafana/service_dashboard.py:524-549`). Set `No requests in range` on the SLI, the error budget and the burn rate tiles. The generator builds one headroom tile for each resource of `spec.saturation` (`_capacity`, `src/devops_cli/grafana/service_dashboard.py:866`), and only the CPU use query applies `rate()` to a `_total` metric (`_RESOURCES["cpu"].use`, `:250`). So in that loop set `f"No {found.name} usage in range"` (`No CPU usage in range`) on the headroom tile of the `cpu` resource, and no text on the headroom tile of the `memory` resource, because its use query reads the gauge `container_memory_working_set_bytes`. Leave the SLO target tile without a text, because its query returns a constant.

  Verification: `uv run pytest -n 4 tests/grafana/test_service_dashboard.py` passes. The dashboards of `services.toml` are in `dan-petty/homelab`, not in this repository, so `devops grafana dashboards generate --check` has no spec file here; `dan-petty/homelab#1413` regenerates them after the release of this change, and it sets `noValue` on the 5 stat panels of the hand-written dashboards `ingress-tunnel.json` and `system-topology.json`.

## 4. State the empty case of the 48 panels of six dashboards

Kind: data. Reads: `k8s/devops/dashboards/*.json`, `design.md`. Changes: `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-brain.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`, `tests/grafana/test_grafana_dashboards.py`.

- [ ] 4.1 Run `uv run devops grafana dashboards lint k8s/devops/dashboards` and set `fieldConfig.defaults.noValue` on each of the 31 `stat`, `barchart` and `bargauge` panels that it names, with the value of the table of `design.md`: `0` on the 26 count panels and the text that names the missing measurement on the 5 share panels (`No gateway spend in range`, `No reads in range`, `No implement rounds in range`, `No delivered items in range`, `No measured answers in range`). Panel 12 of `roadmap-pipeline.json` is one of the share panels: its counter `devops_cli_roadmap_resolve_useful_total` has no series before its first event, so it gets `No measured answers in range`.
- [ ] 4.2 Set `No events in range` on the 6 `table` panels: panels 3, 4 and 35 of `devops-ai-rag.json` and panels 11, 18 and 24 of `devops-cli.json`.
- [ ] 4.3 Set the text of the 4 bar panels that #9527 names in cause 4 and the lint does not reach: `No retries in range` on panel 54, `0` on panels 80 and 914, and `No soft-cap decisions in range` on panel 915 of `roadmap-service-telemetry.json`. Set `No events in range` on the 5 `timeseries` panels 46, 60, 61, 76 and 77 of the same file, and on panels 10 and 22 of `project-brain.json`, which read event counters that have no series before the first event.
- [ ] 4.4 Rename `test_product_dashboards_have_sentence_case_titles_and_descriptions` (`tests/grafana/test_grafana_dashboards.py:1721`) to `test_product_dashboards_have_no_warning`, and say in its docstring that it holds every warning of the tree, the three empty-case rules included.

  Verification: `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 6 warning(s).` — the 6 blocked panels of task 5, on a tree that holds #9708. `grep -c '"noValue"' k8s/devops/dashboards/*.json` gives `ai-spend.json` 9, `devops-ai-rag.json` 10, `devops-cli.json` 5, `project-brain.json` 3, `roadmap-pipeline.json` 6, `roadmap-service-telemetry.json` 15, which sums to 48; `project-metrics.json` is not a file of this change.

## 5. Name the blocking issue on the 6 panels

Kind: data. Reads: `k8s/devops/dashboards/*.json`, `src/devops_cli/grafana/linter.py`. Changes: `k8s/devops/dashboards/roadmap-service-telemetry.json`.

- [ ] 5.1 Name `dan-petty/homelab#293` in the description of the six `Job grade` panels 903 to 908 of `roadmap-service-telemetry.json`, with a sentence that says the Loki ruler does not remote-write the `devops_cli:job_*` recording rules.
- [ ] 5.2 Leave `project-metrics.json` as it is: #9708 closes #9228 and removes the `repo` matcher from its panels 22 and 23, so they need no issue text.

  Verification: `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).` and exits 0. `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k product_dashboards` passes.

## 6. Document the rules

Kind: documents. Reads: `k8s/README.md`, `docs/DESIGN.md`, `tests/grafana/test_grafana_dashboards.py`. Changes: `k8s/README.md`, `docs/DESIGN.md`, `tests/grafana/test_grafana_dashboards.py`.

- [ ] 6.1 Add two bullets to the Dashboards section of `k8s/README.md` (`:309-318`): a `stat`, `barchart` or `bargauge` panel whose query applies `increase()` or `rate()` to a metric name that ends in `_total` sets `fieldConfig.defaults.noValue` to `0` for a count or to a text that names the missing measurement for a share, a `table` panel of that kind sets `No events in range`, and a panel whose query selects a metric that an open issue blocks names that issue in its description (`dan-petty/homelab#293`, #9527).
- [ ] 6.2 Add `noValue`, `No events in range` and `homelab#293` to the term tuple of `test_k8s_readme_documents_dashboard_lint_rules_and_unbounded_labels` (`tests/grafana/test_grafana_dashboards.py:907`).
- [ ] 6.3 Say in the Grafana row of `docs/DESIGN.md` (`:259`) that a panel of a counter sets `fieldConfig.defaults.noValue` so that a reader sees the empty case, and that the linter checks the colors, the units and the empty case of the own dashboards.

  Verification: `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k dashboard_lint_rules` passes, `uv run devops docs check` passes, and `make lint` reports no finding.

## Workflow follow-up

- Archive the change with `openspec archive 9527-name-the-empty-case-of-the --yes` after the merge, so the deltas reach `openspec/specs/grafana-dashboard-lint/` and `openspec/specs/service-dashboard-template/`.
- Pending an agent: run `uv run devops grafana dashboards lint k8s/devops/dashboards` after the merge and post in one comment on #9527 that it prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).`
- `dan-petty/homelab#1413` clears the 13 warnings that the new lint rule finds in `k8s/monitoring/dashboards` after the release of this change. It covers 4 dashboards: it regenerates the 2 generated service dashboards (`devops-sre-service.json` and `devops-roadmap-service.json`, 8 panels) and it sets `noValue` on the 5 stat panels of the 2 hand-written dashboards (`ingress-tunnel.json` panels 9, 10 and 11, `system-topology.json` panels 3 and 5). Its comment of 2026-12-13 names each panel. The blocked-panel rule reads only the `devops_cli:job_*` recording rules, so it gives no warning for panel 16 `RAG Knowledge Drift & Upstream Status History` of `system-topology.json` and the count stays 13.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- The panels that #9527 measures empty and that its 4 causes do not name keep Grafana's `No data` text: the plan run has no live Prometheus to name them. For example `project-brain.json` has 9 empty panels in the table of #9527 and the causes reach 3. #9153 is closed and #9647 is live, so no open issue blocks a brain panel. #9727 is the follow-up issue that measures these panels with the Grafana query API and sets a `noValue` text or names a blocking issue on each. The implement pull request meets acceptance 1 of #9527 for the panels of the four causes, and #9727 carries the rest of it.
