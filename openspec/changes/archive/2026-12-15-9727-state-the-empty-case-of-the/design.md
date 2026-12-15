# Design

## Context

See `proposal.md` for the defect and its evidence. The change touches three places:

- `lint_dashboard` (`src/devops_cli/grafana/linter.py:805`) walks every panel, the panels of a collapsed row included (`_flatten_panels`, `:158`), and runs `_check_structure` and `_check_design` only for a dashboard that is not an upstream copy (`:819-821`). `_check_panel_design` (`:678`) returns before the color and override checks when a panel holds no `field_config` (`:690`).
- `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`) holds `color`, `custom`, `mappings`, `thresholds` and `unit`. #9527 adds `no_value` with the alias `noValue`.
- `service_dashboard.py` builds its panels in `_chart` (`:469`), `_tile` (`:524`), `_log_panel` (`:884`), `_profiles` (`:921`) and `_jobs_table` (`:1062`). A row is a `dashboard_builders.Row` and holds no field configuration.

The seven dashboards hold 161 panels with a query target and 33 rows. #9527 sets a `noValue` on 48 panels and names a blocking issue on 6 panels; this change fills the other 113. The test spec of the generator holds 17 visualisation panels; #9527 sets the text of its 4 counter tiles.

## Goals / Non-Goals

**Goals:**

- The lint reads `fieldConfig.defaults.noValue` and warns for each panel with a target that does not state it.
- Every panel with a target in the seven dashboards states a non-empty text, and a new panel that omits it fails the lint.
- Every visualisation panel that the generator builds states a non-empty text.
- The seven dashboards and a generated dashboard pass `devops grafana dashboards lint` with zero errors and zero warnings.

**Non-Goals:**

- No live Prometheus measurement. The rule proves the text exists, not which panels are empty.
- No per-panel text that names each query. A panel that #9527 gives a specific text keeps it; each other panel gets one shared text.
- No rule over a panel with no target. A row and a text panel show no query result.
- No change to the 3 rules, the 48 values or the 4 tile texts that #9527 adds.

## Decisions

1. **The rule extends `devops grafana dashboards lint` and warns.** `lint_dashboard` already walks the panels and formats a finding per panel, and `_check_design` runs only for a dashboard that is not an upstream copy. A helper reads `panel.field_config.defaults.no_value if panel.field_config else None`, warns when a panel has a target and the value is unset or empty, and names the panel and `noValue`. The rule is a warning because a dashboard with no text still renders; the repository uses an error for a defect that hides or breaks a panel, and #9527's empty-case rules are warnings. The test that holds every warning of the product dashboards (`tests/grafana/test_grafana_dashboards.py:1722`) catches it. The command exits 1 only on an error (`src/devops_cli/commands/grafana.py:513`), so the acceptance is `0 warning(s)`, not the exit status.

2. **The rule covers every panel with a target, not the 10 panels that the issue names.** The issue counts 36 empty panels and names 10 of one file. A rule over the 161 panels fixes the cause at its source (AGENTS.md rule 11) and fails when a new panel omits the text. #9527 reaches 48 panels; this change reaches the other 113, the 10 named `project-brain.json` panels included. A panel with a target and no text is in the set; a row and a panel with no target are not.

3. **The panels that #9527 leaves blank get one shared text, `No data in the selected range.`** The text states the empty case without claiming which series is missing, and the validator needs only a non-empty string. #9527's specific texts (`0` on a count, a text that names a missing measurement on a share, `No events in range` on a table or a time series) stay, because they are non-empty and because #9527's tests assert them. Two #9527 choices do not stay: #9527 sets no text on the headroom tile of the memory resource and on the SLO target tile, and the broad rule warns on each panel with a target, so both tiles get `_NO_VALUE`. The constant `_NO_VALUE` lives in `src/devops_cli/grafana/service_dashboard.py`, the one module that writes it; the seven JSON files hold the same literal. The lint does not read the literal, only its length.

4. **The generator sets the text in each panel builder.** `_tile`, `_chart`, `_log_panel`, `_profiles` and `_jobs_table` call `.no_value(...)`. A tile that #9527 gives a text keeps it; each other visualisation panel gets `_NO_VALUE`. The SDK gives `no_value` to every one of those builders (`grafana_foundation_sdk/builders/stat.py:463`), so no JSON is edited by hand. A row is exempt because it holds no field configuration.

5. **The tests go in the existing test files, with inline payloads.** `tests/grafana/test_grafana_dashboards.py` already imports `lint_dashboard`, `load_dashboard` and `FieldDefaults`, and holds the test that asserts the product dashboards have no warning. `tests/grafana/test_service_dashboard.py` already builds a dashboard from `_spec` and lints it. Inline payloads create no new fixture path, so this plan and the open plan of #9527 create no shared path. The tests assert the rule offline: a complete dashboard that passes every other rule, so the only finding is the one under test.

6. **The change follows #9527 and keeps one `no_value` field.** The plan of #9527 is merged on `origin/main` (the change folder `openspec/changes/9527-name-the-empty-case-of-the/`), and its implementation is not. It adds the field, the 3 rules and the 48 values. This change is implemented after #9527 merges. It reads the field, adds the broad rule and fills the other panels. A second field definition or an overwrite of #9527's values would conflict with that change and fail its tests. The broad rule also changes 2 things that #9527 asserts, and tasks 1.6 and 2.3 edit them: `test_stat_tiles_state_their_empty_case` asserts that the memory headroom tile holds no text (the tile now holds `_NO_VALUE`, and the spec delta modifies the #9527 requirement), and the fixtures and payloads of #9527 that hold a panel with a target and no `noValue` now give a second warning (the fixture `blocked_panel_without_issue` and the tests `test_counter_without_no_value` and `test_counter_table_without_no_value`). Task 1.5 edits the 3 tests of the base that the rule breaks.

## Rejected alternatives

- **Edit only the 10 panels that the issue names.** The issue counts 36 empty panels and names 10 in `project-brain.json`; the other 26 and a new panel keep the `No data` text. The broad rule is the check that fails when the problem returns.
- **Measure the 154 queries with a live Prometheus before the change.** The plan run has no live Prometheus, and the repository holds no command that runs the 154 queries. A measurement would name the empty panels of one day; the text on every panel states the empty case on any day. The measurement is not a gate.
- **Set `0` on every panel.** A share would read `0 %` when no denominator was measured; the refine block of #9527 rejects it for `Steward useful share`, and `project-brain.json` panel 5 `Valkey fallback share` has the same shape. A count and a share need different texts.
- **Write a per-panel text that names each query.** Each text needs its own review and no test can check its meaning. One shared text states the empty case, and the panel title and description already name the measurement.
- **Add a standalone `devops grafana dashboards empty-case` command or a script.** It would duplicate the dashboard discovery (`lint_dashboard_files`, `src/devops_cli/grafana/linter.py:891`), the schema and the finding format. The existing lint already runs over the seven files.
- **Adopt `grafana/dashboard-linter`.** It reads dashboard files, runs no query and writes no `fieldConfig.defaults.noValue` into the existing JSON, as the alternatives block of the issue records. A new dependency would not cover the need.
- **Leave the generator.** Each generated service dashboard would carry 13 warnings and a blank panel, and `devops grafana dashboards generate` would write the defect again.
- **Set the text only on the stat tiles of the generator.** The 8 time series, the 2 log panels, the jobs table and the flamegraphs stay blank. The issue's empty case is a property of a panel, not of a stat.
- **Make the rule an error.** `devops grafana dashboards lint` would exit 1 on a dashboard that renders, and #9527's empty-case rules are warnings. The warning test is the gate.
- **Add the field and the rule without #9527.** The two changes would add `no_value` twice and edit the same 48 panels, and #9527's tests would fail. The issue names #9527 as the dependency.

## Risks / Trade-offs

- **The set is by rule, not by measurement.** The plan run has no live Prometheus, so the text proves the empty case exists, not that a given panel was empty. → Every panel with a target states the text, so the 10 named panels and the other 26 of the issue are covered without a measurement. The 6 panels that #9527 blocks (`dan-petty/homelab#293`) name the issue and also state the text.
- **The implementation of #9527 is not merged at the plan run.** Its 48 values do not exist on the default branch today. → The change is implemented after #9527 merges and keeps its values. The first task runs the lint as a census; a panel that still lacks a text is in the 113 of this change.
- **The warning adds 113 findings on the base tree.** → The dashboards and the test change in the same pull request, and the census names each panel before the full test runs.
- **The shared text does not name the missing measurement.** A reader sees the range but not which series is absent. → The panel title and description name the measurement, and the text states the empty case that the issue asks for. A per-panel text is a separate improvement.
- **The homelab dashboards get the warning at the next pin.** `devops grafana dashboards lint` with no path also lints `k8s/monitoring/dashboards`, and the homelab spec `environment-dashboards` requires each dashboard there to pass the lint of the pinned release. A count of 6 of the 21 dashboards found 104 panels with a target and no `noValue`, and `dan-petty/homelab#1413` covers only the 13 warnings of #9527. → `dan-petty/homelab#1426` holds the work: it sets `noValue` on the hand-written panels and regenerates the service dashboards. Homelab keeps its warnings until the pinned release moves.
- **The broad rule breaks tests that the base and #9527 hold.** 3 tests of `tests/grafana/test_grafana_dashboards.py` build a panel with a target and no `noValue`, and 3 items of #9527 (the fixture `blocked_panel_without_issue` and the tests `test_counter_without_no_value` and `test_counter_table_without_no_value`) assert exactly one warning for such a panel. → Tasks 1.5, 1.6 and 2.3 edit each of them in the same pull request, and task 6.1 runs every test file that lints a dashboard.
- **A panel with no field configuration gets the warning.** `_check_panel_design` returns early today (`src/devops_cli/grafana/linter.py:690`), so the new helper runs before that return and reads `None`. → The fix is to add `fieldConfig.defaults.noValue`, which the rule asks for by name.

## Open Questions

- None. The text of a panel that #9527 leaves blank is decided here; a panel that needs its own words is a later change.
