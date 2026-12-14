# Tasks

The tasks run on the tree where #9527 is merged. #9527 adds `no_value` to `FieldDefaults`, three empty-case rules to the lint, and the texts of 48 panels and 4 tiles. This change keeps every value of #9527, except the 2 that the broad rule makes false: the memory headroom tile and the SLO target tile of the generator, which #9527 leaves with no text. It edits the tests and fixtures of #9527 that the broad rule or those 2 texts make false (1.6 and 2.3), and adds the remaining texts. When the implementation of #9527 is not merged, the first group stops and reports the blocker.

## 1. The lint reports a panel with a target and no text

Kind: behavior. Reads: `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/commands/grafana.py`, `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_dashboards_no_value.py`. Changes: `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_dashboards_no_value.py`, `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json`.

- [ ] 1.1 Write the failing tests in `tests/grafana/test_grafana_dashboards.py`. Each builds a complete dashboard that passes every other rule: the uid and title, a description, the tags `["dan-petty/devops-cli", "telemetry"]`, one `dashboards` link by the tag `dan-petty/devops-cli`, the timezone `utc`, the refresh `1m`, and one `stat` panel id 1 with a sentence-case title, a description, the unit `short`, a datasource, a `gridPos` and one target with the expression `up` and the refId `A`. `test_a_panel_with_a_target_and_no_no_value_is_reported` leaves `fieldConfig.defaults.noValue` out and asserts that the report holds one warning that names the panel and `noValue`. `test_a_panel_with_a_target_and_a_no_value_is_accepted` adds `"noValue": "No data in the selected range."` to the defaults and asserts that the report holds no finding for the panel. `test_a_row_and_a_text_panel_with_no_target_get_no_no_value_warning` adds a row panel and a `text` panel with no targets and asserts that no issue of the report names `noValue`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` fails 1 test on the base: `test_a_panel_with_a_target_and_no_no_value_is_reported`, because the lint has no rule. The accepted case and the no-target case pass on the base, because `FieldDefaults` ignores an unknown key and no rule exists; they guard the rule of 1.3.
- [ ] 1.2 Add `no_value: str | None = Field(default=None, alias="noValue")` to `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`). #9527 adds this field before this change runs, so the tree keeps one definition and this task adds no second one. The model then reads `"noValue": "No data in the selected range."` from a dashboard and gives `None` when the key is absent.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k 'no_value and (accepted or no_target)'` passes 2 tests. The `reported` test needs the rule of 1.3, so it still fails here.
- [ ] 1.3 Add the rule to `src/devops_cli/grafana/linter.py` and call it from `_check_design` (`:703`) beside `_check_panel_design`, before the `field_config is None` return of `_check_panel_design` (`:690`). A helper reads `panel.field_config.defaults.no_value if panel.field_config else None`, skips a row and a panel with no targets, and returns one warning for each other panel whose value is unset or empty: `f"Panel {panel.title!r} has a query target and no noValue; set fieldConfig.defaults.noValue to the text of the empty case (#9727)"`. The rule runs only for a dashboard that is not an upstream copy, as `_check_design` does.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` passes 3 tests.
- [ ] 1.4 Run the census on the seven dashboards. On the tree after #9527 it prints 113 warnings, one for each panel with a target that #9527 leaves without a text. If it names a panel outside the 113 of `design.md`, decide that panel as removed, restricted or allowlisted with a reason in the pull request, or name a follow-up issue. Before #9527 it prints 161 warnings.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards`
- [ ] 1.5 Edit the 3 existing tests of `tests/grafana/test_grafana_dashboards.py` that the rule of 1.3 breaks. Each builds an inline payload with a panel that has a target and no `noValue`, and asserts no warning. Add `"fieldConfig"` with `"defaults": {"noValue": "No data in the selected range."}` (keep the `unit` the payload already holds) to each panel of these payloads, so each test keeps its own purpose:
  - `test_github_datasource_target_accepts_query_type_and_rejects_missing` (`:1262`): the helper `_github_panel` gives its panel the text, so `ok_report.issues == []` holds and the second report still holds the one error of the missing query type.
  - `test_linter_allows_acronyms_units_and_proper_names_in_panel_title` (`:1540`): each panel of the payload gets the text.
  - `test_linter_exempts_row_panels_and_upstream_copies_from_title_and_description_rules` (`:1592`): the compliant panel gets the text. The upstream copy needs none, because the rule runs only for a dashboard that is not an upstream copy.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py` fails exactly these 3 tests after 1.3 and before this task (the fourth failure, `test_product_dashboards_have_sentence_case_titles_and_descriptions`, is the test of 4.2, which passes after group 4). The command passes in full after group 4.
- [ ] 1.6 Edit the tests and fixtures of #9527 that the rule of 1.3 makes false. #9527 expects exactly one warning from the lint of each of 3 fixtures, and each of them holds a panel with a target and no `noValue`:
  - `tests/fixtures/dashboards/blocked_panel_without_issue/dashboard.json`: add `"noValue": "0"` to the defaults of its panel, so the lint of the folder still prints exactly one warning, the blocked-panel warning. Its test `test_blocked_panel_without_issue` keeps its assertion.
  - `test_counter_without_no_value` and `test_counter_table_without_no_value`: the panel of each fixture must not hold a `noValue`, so the lint of each folder now prints two warnings, the warning of #9527 and the warning of 1.3. Change the assertion of each test to find the warning of #9527 by its text (`noValue` with `counts a counter`) and to assert that the second warning is the one of 1.3 (`has a query target and no noValue`).
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py` passes all 7 tests, and `$ uv run devops grafana dashboards lint tests/fixtures/dashboards/blocked_panel_without_issue/` prints one warning.

## 2. The generated dashboard states the empty case of every panel

Kind: behavior. Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`. Changes: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`.

- [ ] 2.1 Write `test_every_generated_panel_states_its_empty_case` in `tests/grafana/test_service_dashboard.py`. It builds `service_dashboard(_spec(repo="shop"))`, loads it with `load_dashboard`, lints it with `lint_dashboard`, asserts that the report holds no warning, and asserts that each panel from `_panels(dashboard["panels"])` holds a non-empty `fieldConfig.defaults.noValue`. The field `repo` gives the dashboard its folder link and tag, so the structure rule gives no warning; the empty-case rule is the one under test. The test also builds `service_dashboard(_spec(repo="shop", jobs=True))` and asserts that the jobs table and the work log hold a non-empty text, because those two panels are optional and the default spec does not build them.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k test_every_generated_panel_states_its_empty_case` fails 1 test on the base: no panel holds the key. The full name keeps `test_stat_tiles_state_their_empty_case` of #9527 out of the selection, because the substring `empty_case` is in both names and group 1 makes that test fail until task 2.3.
- [ ] 2.2 Add `_NO_VALUE: Final = "No data in the selected range."` to `src/devops_cli/grafana/service_dashboard.py` and call `.no_value(...)` in `_chart` (`:469`), `_tile` (`:524`), `_log_panel` (`:884`), `_profiles` (`:921`) and `_jobs_table` (`:1062`). A tile that #9527 gives a text keeps it; each other visualisation panel gets `_NO_VALUE`, the headroom tile of the memory resource and the SLO target tile included, because the rule of 1.3 warns on each panel with a target. A row is a `dashboard_builders.Row` and gets no call.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k test_every_generated_panel_states_its_empty_case` passes. Do not run the full file here: `test_stat_tiles_state_their_empty_case` of #9527 asserts that the memory headroom tile holds no text, so it fails until task 2.3.
- [ ] 2.3 Edit `test_stat_tiles_state_their_empty_case` of #9527 in `tests/grafana/test_service_dashboard.py`. Its assertion that the tile `Headroom: memory under the limit` holds no `noValue` text becomes an assertion that it holds `_NO_VALUE`, and if it asserts no text on the SLO target tile, that assertion becomes the same. The CPU, SLI, error budget and burn rate texts of #9527 stay. The spec delta of this change holds the matching MODIFIED requirement.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py` passes.

## 3. The first four dashboards state the empty case of every panel

Kind: data. Reads: `k8s/devops/dashboards/ai-spend.json`, `k8s/devops/dashboards/devops-ai-rag.json`, `k8s/devops/dashboards/devops-cli.json`, `k8s/devops/dashboards/project-brain.json`. Changes: the same four files.

- [ ] 3.1 Set `"noValue": "No data in the selected range."` on each panel with a query target that holds no `fieldConfig.defaults.noValue`: 10 panels of `ai-spend.json`, 2 of `devops-ai-rag.json`, 11 of `devops-cli.json` and 17 of `project-brain.json`. Create `fieldConfig` and its `defaults` on the 2 logs panels that hold none (`devops-cli.json` panel 20 and `project-brain.json` panel 27). Keep every value that #9527 sets, and keep the text of a panel that holds one. The 10 `project-brain.json` panels of the issue, 6, 7, 12, 13, 14, 15, 19, 21, 23 and 25, are in the 17.
  - Verification: `$ grep -c '"noValue"' k8s/devops/dashboards/ai-spend.json k8s/devops/dashboards/devops-ai-rag.json k8s/devops/dashboards/devops-cli.json k8s/devops/dashboards/project-brain.json` prints 19, 12, 16 and 20.

## 4. The last three dashboards state the empty case of every panel

Kind: data. Reads: `k8s/devops/dashboards/project-metrics.json`, `k8s/devops/dashboards/roadmap-pipeline.json`, `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/grafana/test_grafana_dashboards.py`. Changes: the same four files.

- [ ] 4.1 Set `"noValue": "No data in the selected range."` on each panel with a query target that holds no `fieldConfig.defaults.noValue`: 18 panels of `project-metrics.json`, 16 of `roadmap-pipeline.json` and 39 of `roadmap-service-telemetry.json`. Keep every value that #9527 sets, and keep the description that names the blocking issue on the 6 panels of `dan-petty/homelab#293` (panels 903 to 908 of `roadmap-service-telemetry.json`). The text states the empty case next to the issue name.
  - Verification: `$ grep -c '"noValue"' k8s/devops/dashboards/project-metrics.json k8s/devops/dashboards/roadmap-pipeline.json k8s/devops/dashboards/roadmap-service-telemetry.json` prints 18, 22 and 54.
- [ ] 4.2 Extend the test that holds every warning of the product dashboards. At the base it is `test_product_dashboards_have_sentence_case_titles_and_descriptions` (`tests/grafana/test_grafana_dashboards.py:1722`); #9527 renames it to `test_product_dashboards_have_no_warning`. Its docstring says that it holds every warning of the seven files, the `noValue` rule included, and its assertion stays `findings == []`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k product_dashboards`
- [ ] 4.3 Prove the rule on the seven dashboards after every panel holds a text.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).`

## 5. Document the rule

Kind: documents. Reads: `k8s/README.md`, `docs/DESIGN.md`, `tests/grafana/test_grafana_dashboards.py`. Changes: `k8s/README.md`, `docs/DESIGN.md`, `tests/grafana/test_grafana_dashboards.py`.

- [ ] 5.1 Add one bullet to the Dashboards section of `k8s/README.md` (`:312-322`): every panel with a query target sets `fieldConfig.defaults.noValue`, the lint reports a warning when the text is unset or empty, and a panel that states the empty case passes. Say in the Grafana row of `docs/DESIGN.md` (`:259`) that a panel states what it shows when its query returns no series. Add `noValue` and `No data in the selected range.` to the term tuple of `test_k8s_readme_documents_dashboard_lint_rules_and_unbounded_labels` (`tests/grafana/test_grafana_dashboards.py:907`).
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k dashboard_lint_rules`
- [ ] 5.2 Prove that the documents and the change folder agree.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md docs/DESIGN.md`

- [ ] 5.3 Check that the 3 MODIFIED requirements of `specs/grafana-dashboard-lint/spec.md` replace the 3 requirements of #9527 that this change makes false: `Each counter panel states its empty case` (the grep scenario with the counts 9, 10, 5, 3, 6 and 15, which sum to 48, because tasks 3.1 and 4.1 raise each count to the number of panels with a target), `The lint reports a stat or bar counter panel with no noValue` and `The lint reports a table counter panel without the no-events text` (each scenario says that the issues hold one warning, and task 1.6 makes it two).
  - Verification: `$ uv run devops openspec validate 9727-state-the-empty-case-of-the --strict`

## 6. Integration checks

Kind: other. Changes: none.

- [ ] 6.1 Run the targeted tests of the change, and every other test that lints a dashboard.
  - Verification: `$ uv run pytest -n 4 tests/grafana tests/commands/test_cli_format_adoption.py tests/commands/test_telemetry_monitoring_dry_run.py tests/commands/test_environment_root_commands.py tests/commands/test_api_command_names.py`
- [ ] 6.2 Run the lint gate of the repository.
  - Verification: `$ make lint`
- [ ] 6.3 Run the test gate of the repository.
  - Verification: `$ make test`

## Workflow follow-up

- Pending an agent: work `dan-petty/homelab#1426` after the release that holds this change. It sets `noValue` on the hand-written homelab panels that have a target, and regenerates the service dashboards. `dan-petty/homelab#1413` covers only the 13 warnings of #9527.
- The four MODIFIED requirements of this change (`The stat tiles state their empty case` in `service-dashboard-template`, and `Each counter panel states its empty case`, `The lint reports a stat or bar counter panel with no noValue` and `The lint reports a table counter panel without the no-events text` in `grafana-dashboard-lint`) need the requirements of #9527 in `openspec/specs/`. `devops openspec validate` prints an INFO line for each spec file that holds a MODIFIED header not yet in `openspec/specs/` (2 lines, because it names only the first failing header of each file), until #9527 is archived; archive #9527 first, then this change.
- Archive the change as the last commit of the pull request: `uv run devops openspec archive 9727-state-the-empty-case-of-the`.
- Pending an agent: run `uv run devops grafana dashboards lint k8s/devops/dashboards` after the merge and post in one comment on #9727 that it prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).`
- Pending an agent: run `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py tests/grafana/test_service_dashboard.py` after the merge and post in the same comment that both files pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
