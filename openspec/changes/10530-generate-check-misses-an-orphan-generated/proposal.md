# Report orphan generated dashboard files in the check

## Why

Issue #10530 reports that `devops grafana dashboards generate --check <spec_file>` exits 0 and says that all generated files are up to date when a generated `<uid>.json` or `<uid>-rules.yaml` stays in the folder of the spec file after its `[[service]]` table leaves the file. `check_dashboards` (`src/devops_cli/grafana/service_dashboard.py:1378`) loops over `expected_outputs(spec_file)` (`:1358`) only, so it never reads a generated file that no table names. The orphan dashboard stays in Grafana, and the orphan rules file stays in the Prometheus rule loader with series that nothing refreshes.

## What Changes

- `src/devops_cli/grafana/service_dashboard.py`: `check_dashboards` calls `expected_outputs` one time and keeps its current drift check. It then scans the folder of the spec file and returns each generated file there that is not an expected path. A dashboard JSON file is generated when its `tags` list holds `generated`, the value that the template writes in `_TAGS` (`:157`, `:1267`). A rule file is generated when its name ends with `RULES_SUFFIX`, `-rules.yaml` (`:79`). A hand-kept or upstream dashboard JSON file without that tag is not reported. A file that is not valid JSON, is not a JSON object, or has no `tags` list is not a generated dashboard. Drifted expected paths stay in `expected_outputs` order, and orphan paths follow in sorted order.
- `src/devops_cli/grafana/service_dashboard.py`: add a module constant for the `generated` tag and small helpers that test one path. Reuse `DASHBOARD_SUFFIX`, `RULES_SUFFIX` and `expected_outputs`. Add no new parser, state file, dependency or setting.
- `src/devops_cli/commands/grafana.py` and `src/devops_cli/lang/en/help.py`: the help text of `devops grafana dashboards generate` states the generated-file rule, and the command docstring says that an orphan generated file also exits 1. The command already prints each path that `check_dashboards` returns and exits 1 (`src/devops_cli/commands/grafana.py:553-560`), so the error message and the success message do not change.
- `tests/grafana/test_service_dashboard.py`: add tests for a table that leaves a 2-table spec file, for a hand-kept dashboard without the `generated` tag, for the CLI exit status and printed paths with and without the orphan files, and for the help text. Keep the existing drift test.
- `docs/DESIGN.md`: the Grafana row states the orphan rule and names #10530. `docs/commands/grafana.md` is generated again with `uv run devops docs generate` because the command docstring and option help change.
- The change alters what `devops grafana dashboards generate --check` reports and what `check_dashboards` returns. Both are observable behavior, so the change carries a spec delta for `service-dashboard-template`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `service-dashboard-template`: five requirements are added. A generated file is identified by the `generated` tag of a dashboard JSON file or the `-rules.yaml` suffix of a rule file. `check_dashboards` returns each orphan generated file in the spec folder. `devops grafana dashboards generate --check` exits 1 and names each orphan generated file, and exits 0 when no orphan exists. A hand-kept dashboard without the `generated` tag is not reported. The help text of the command states the generated-file rule.

## Impact

- `src/devops_cli/grafana/service_dashboard.py`
- `src/devops_cli/commands/grafana.py`
- `src/devops_cli/lang/en/help.py`
- `tests/grafana/test_service_dashboard.py`
- `docs/DESIGN.md`
- `docs/commands/grafana.md` (generated)
- No change to `expected_outputs`, `write_dashboards`, `burn_rate_rules_yaml`, `service_dashboard`, `DASHBOARD_SUFFIX`, `RULES_SUFFIX`, the dashboard tags, the rules YAML, the dashboard linter, `ServiceSpec`, or the commands other than the help text of `devops grafana dashboards generate`.
- No change to the error messages `ERRORS.grafana.generate_drift` or `MESSAGES.grafana.generate_check_passed`.
- No new dependency, setting, manifest or state file.

## Feasibility

**Premise verdict:** holds

- Current code reads only expected outputs. `check_dashboards` at `src/devops_cli/grafana/service_dashboard.py:1378-1384` calls `expected_outputs(spec_file)` in its loop and returns only the expected paths whose content is missing or differs. `expected_outputs` at `:1358-1366` builds `<uid>.json` and `<uid>-rules.yaml` for each table only. `git grep -n check_dashboards src tests` prints one caller, `src/devops_cli/commands/grafana.py:553`.
- Reproduction on this checkout: a temporary folder with `services.toml` holding 2 `[[service]]` tables (`shop-cart` and `shop-orders`) ran `uv run devops grafana dashboards generate <spec_file>` and wrote 4 files. A script removed the `shop-orders` table and left both `shop-orders` files in place. `uv run devops grafana dashboards generate --check <spec_file>` printed `All 2 generated dashboard and rule file(s) are up to date.` and exited 0. `expected_outputs` named only `shop-cart.json` and `shop-cart-rules.yaml`; `check_dashboards` returned `[]`; the folder held 5 files, 4 of them generated. The same run on the base without the edit thus confirms the defect.
- The generated-file marks already exist. The generated dashboard JSON has `tags` equal to `["sre", "service", "generated"]`, from `_TAGS` at `src/devops_cli/grafana/service_dashboard.py:157` and `.tags([*_repo_tags(spec), *_TAGS])` at `:1267`. The rule file name is `f"{spec.uid}{RULES_SUFFIX}"` at `:1364`, with `RULES_SUFFIX = "-rules.yaml"` at `:79`. `burn_rate_rules_yaml` at `:775-777` writes only `yaml.safe_dump(burn_rate_rules(spec), sort_keys=False)`, so the rules YAML has no tag field.
- Census of the new guard over dashboard JSON files: a probe over `k8s/devops/dashboards/*.json` listed 7 tracked dashboard JSON files and 0 with `generated` in their `tags` (`k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-brain.json`, `project-metrics.json`, `roadmap-pipeline.json` and `roadmap-service-telemetry.json`). Each member is decided as not generated, because it has no `generated` tag, and stays out of the result. `git ls-files | grep -c -- '-rules.yaml$'` printed 0, so this checkout has no rule file that the suffix rule classifies. In the reproduction folder after the table left, the planned rule classifies 4 files as generated (2 dashboards with the tag and 2 `-rules.yaml` files), compared with 2 expected paths: 2 are expected and 2 are orphans. No member is removed or restricted by this change.
- Current help output does not state the rule. `uv run devops grafana dashboards generate --help` printed the docstring of `dashboards_generate` (`src/devops_cli/commands/grafana.py:528-533`) and the `--check` option help (`src/devops_cli/lang/en/help.py:1207-1209`). It names no `generated` tag rule and no rule-file suffix rule.
- Tests and imports are in `tests/grafana/test_service_dashboard.py`: the existing CLI drift test is `test_grafana_dashboards_generate_cli_writes_and_checks_drift` at `:1241-1274`, and the module already imports `main`, `service_dashboard` and `load_specs`. `load_specs` at `src/devops_cli/grafana/service_specs.py:246-250` requires at least one `service` table; the planned scenarios keep one table after removing one of 2.
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-18 in the issue body records verdict `none` and `Tool: none found`. The search results list container image and browser file-system pages, which cover no need. No open, maintained tool detects orphan output files of this project's generator. The change reuses `expected_outputs` and adds one comparison of a set of expected paths with the files of the spec folder. Cost to build, keep and fix instead of a tool: about 2,000 tokens to build, 500 tokens to keep and fix, and 15 minutes elapsed. Internal code deleted: none.
