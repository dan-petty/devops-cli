# Proposal

## Why

#9527 measured 36 empty panels in the seven dashboards of `k8s/devops/dashboards/`, but its plan sets a `noValue` text only on the panels that its four causes name. Panels 6, 7, 12, 13, 14, 15, 19, 21, 23 and 25 of `project-brain.json` read `increase()` of a counter, and no cause names them, so they keep the `No data` text of Grafana. A reader cannot tell a missing series from a range with no event, and a new panel regresses the same way because no check asks for the text.

## What Changes

- `FieldDefaults` in `src/devops_cli/grafana/schema.py` reads `fieldConfig.defaults.noValue` as the optional string field `no_value`. #9527 adds the same field; this change keeps one definition.
- `devops grafana dashboards lint` reports a warning for each panel that has one or more query targets and whose `fieldConfig.defaults.noValue` is unset or empty, for a dashboard that is not an upstream copy. The warning names the panel and `noValue`. A panel with a non-empty text gives no such warning, and a panel with no target gives none.
- The seven dashboards of `k8s/devops/dashboards/` set a non-empty `fieldConfig.defaults.noValue` on every panel with a query target. #9527 sets 48 panels; this change sets `No data in the selected range.` on the other 113, the 10 `project-brain.json` panels of the issue included.
- `devops_cli.grafana.service_dashboard` sets a non-empty `noValue` on every visualisation panel that it builds. #9527 sets the text of the 4 counter tiles; this change sets `No data in the selected range.` on the other 13 panels of the test spec, and on each optional panel (the jobs table, the work log and the flamegraphs).
- The Dashboards section of `k8s/README.md` and the Grafana row of `docs/DESIGN.md` state the rule.
- The change deletes no code. The lint finding, the dashboard JSON and the generated dashboard are behavior that a consumer observes, so the change carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grafana-dashboard-lint`: new requirements hold the warning for a panel with a target and no text, the acceptance of a panel with a text, and the seven dashboards that state the empty case of every panel with a target.
- `service-dashboard-template`: a new requirement holds the empty-case text of every visualisation panel that the generator builds.

## Impact

- `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/service_dashboard.py`.
- `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-brain.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`.
- `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_service_dashboard.py`.
- `k8s/README.md`, `docs/DESIGN.md`.
- `dan-petty/homelab#1426` carries the homelab follow-up: `devops grafana dashboards lint` with no path also lints `k8s/monitoring/dashboards`, and the homelab spec `environment-dashboards` requires each dashboard there to pass the lint of the pinned release. A count of 6 of the 21 homelab dashboards found 104 panels with a target and no `noValue`, and the generator now sets `noValue` on 13 more panels of each regenerated service dashboard. `dan-petty/homelab#1413` covers only the 13 warnings of the narrower rule of #9527. #1426 waits for the release that holds this change, so the pin moves only when the homelab dashboards are ready.
- No dependency, no command option and no service change. No metric is added. The live measurement of the 154 queries of #9527 is not a gate: the rule and the text prove the empty case offline.

## Feasibility

Confirmed in this checkout of `devops-cli` 0.341.2 on 2026-12-13:

- The seven dashboards hold 161 panels with a query target and 33 row panels, 194 panels in all. A probe of this plan run (`json.load` over the seven files, counting the `panels` that hold a non-empty `targets`) counts 19 in `ai-spend.json`, 12 in `devops-ai-rag.json`, 16 in `devops-cli.json`, 20 in `project-brain.json`, 18 in `project-metrics.json`, 22 in `roadmap-pipeline.json` and 54 in `roadmap-service-telemetry.json`. Seven of the 161 read `grafana-github-datasource` and hold no PromQL, which is why #9527 measured 154 queries.
- `uv run devops grafana dashboards lint k8s/devops/dashboards` prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).` The tree passes today, so a warning is a new finding.
- `grep -rn '"noValue"' k8s/devops/dashboards/ src/devops_cli/grafana/` finds nothing. `FieldDefaults` (`src/devops_cli/grafana/schema.py:99-106`) holds `color`, `custom`, `mappings`, `thresholds` and `unit`, so the model drops `noValue` and the lint reads `None` for every panel.
- Panels 6, 7, 12, 13, 14, 15, 19, 21, 23 and 25 of `project-brain.json` are `timeseries` panels whose targets apply `increase()` to a counter. A probe of the plan run reads each expression. None is a `stat` or a bar panel, so the rules that #9527 adds do not reach them.
- `grafana-foundation-sdk` 0.0.22, the runtime dependency of the generator, gives `no_value(...)` to the `stat`, `timeseries`, `logs`, `table` and generic panel builders (`grafana_foundation_sdk/builders/stat.py:463`). A dashboard from the test spec with the field `repo` set holds 17 visualisation panels and 5 rows.
- The test that holds every warning of the product dashboards is `test_product_dashboards_have_sentence_case_titles_and_descriptions` (`tests/grafana/test_grafana_dashboards.py:1721`). #9527 renames it to `test_product_dashboards_have_no_warning`.
- #9527 is not merged on `origin/main`: `git log origin/main --oneline | grep 9527` finds no plan commit, and its plan is on the branch `origin/fix/9527-name-the-empty-case-of-the`. Its plan adds `no_value` to `FieldDefaults`, three rules to the lint, and texts to 48 panels and 4 tiles. This change follows #9527, is implemented after it merges, and keeps every value that #9527 sets.

## Existing Tool Considered

The alternatives check of 2026-12-13 records the verdict `none` with no tool. It considered `grafana/dashboard-linter` (Apache-2.0, last activity 2026-12-11) and `grafana/grafonnet` (Apache-2.0, last activity 2026-12-09), and found that neither writes `fieldConfig.defaults.noValue` into the existing dashboard JSON: the linter reads dashboard files and runs no query, and Grafonnet generates Jsonnet sources while the repository holds JSON dashboards. The change builds a small rule in the existing `devops grafana dashboards lint` instead. Written cost to build, keep and fix that rule: about 30,000 to 60,000 tokens and 1 to 2 hours. No internal code is deleted; the rule extends the existing validator.
