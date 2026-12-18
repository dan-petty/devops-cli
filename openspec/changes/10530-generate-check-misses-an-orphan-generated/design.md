# Design: report orphan generated files in the dashboard check

## Context

See `proposal.md` - Why. The check takes a spec file and computes one expected path pair for each `[[service]]` table with `expected_outputs` at `src/devops_cli/grafana/service_dashboard.py:1358-1366`. `check_dashboards` at `:1378-1384` compares only those paths, so the folder of the spec file gets no second scan. The folder can hold hand-kept and upstream dashboards too; a probe of `k8s/devops/dashboards/*.json` found 7 dashboard JSON files and none with `generated` in its `tags`.

Two marks that the generator already writes identify a generated file:

- A dashboard JSON file has `"generated"` in its `tags` list. `_TAGS` is `("sre", "service", "generated")` at `src/devops_cli/grafana/service_dashboard.py:157`, and `_builder` sets the tags at `:1267`.
- A rule file name ends with `RULES_SUFFIX`, `-rules.yaml`, at `:79`, and `expected_outputs` writes `f"{spec.uid}{RULES_SUFFIX}"` at `:1364`. The rule text is YAML from `burn_rate_rules_yaml` at `:775-777`, which has no metadata tag field.

The command calls `check_dashboards` at `src/devops_cli/commands/grafana.py:553`, joins every returned path into `ERRORS.grafana.generate_drift`, and exits 1 at `:553-560`. The help text is the command docstring at `src/devops_cli/commands/grafana.py:528-533` and the `--check` option help at `src/devops_cli/lang/en/help.py:1207-1209`; neither states a generated-file rule.

## Goals / Non-Goals

**Goals:**

- `check_dashboards` returns the drifted expected paths and each orphan generated file in the folder of the spec file.
- `devops grafana dashboards generate --check` exits 1 and prints each orphan generated path; it exits 0 when no orphan generated file exists.
- A hand-kept dashboard JSON file without the `generated` tag is not reported.
- The help text of `devops grafana dashboards generate` states the rule for a generated dashboard file and a generated rule file.

**Non-Goals:**

- No change to `expected_outputs`, `write_dashboards`, the dashboard JSON, the rule YAML, the dashboard tags, the linter, `ServiceSpec`, or the success and error message templates.
- No manifest or state file that lists generated outputs.
- No change to `load_specs`: a spec file with no `service` table stays invalid. The command scenario removes one of 2 tables and keeps one.
- No parser beyond the standard library JSON reader.
- No detection of a hand-kept rule file whose name ends with `-rules.yaml`; the suffix rule from the issue classifies it as generated.

## Decisions

### Scan the spec folder after the expected-output loop

`check_dashboards(spec_file)` calls `expected_outputs(spec_file)` one time and keeps the current loop for missing or differing expected paths. It builds `expected_paths = {path for path, _ in outputs}` and appends each path in `sorted(spec_file.parent.iterdir())` where the path is a file, is not in `expected_paths`, and passes the generated-file test. It returns `drifted + orphans`, so drifted paths keep `expected_outputs` order and orphan paths are sorted.

### Identify a generated file by the existing `generated` tag or `-rules.yaml` suffix

Add a module constant `_GENERATED_TAG: Final = "generated"` next to `_TAGS` and use it in `_TAGS = ("sre", "service", _GENERATED_TAG)`, so the mark that the template writes and the mark that the check reads have one owner.

Add two helpers beside the output functions:

- `_has_generated_tag(path: Path) -> bool`: read the UTF-8 text, decode it with `json.loads`, and return `True` only when the value is a dict, its `tags` value is a list, and `_GENERATED_TAG` is in that list. Catch `(OSError, UnicodeDecodeError, json.JSONDecodeError)` and return `False`, because a file that is not a readable JSON dashboard is not a generated dashboard.
- `_is_generated_file(path: Path) -> bool`: return `True` when `path.name.endswith(RULES_SUFFIX)`, else `path.name.endswith(DASHBOARD_SUFFIX) and _has_generated_tag(path)`.

The `generated` tag is written by every generated dashboard (`:157`, `:1267`), including the 2 dashboards of the reproduction folder after the one table left. The rules YAML has no tag field (`:775-777`), so the name suffix is the only existing mark of a generated rule file. A dashboard JSON file with no `tags` list or no `generated` value returns `False`; the 7 hand-kept repository dashboards from the census all stay out. This uses standard-library `json` and existing constants, and needs no template change and no migration of existing generated files.

### Keep the command flow and its messages

`check_dashboards` already feeds every returned path into the joined list that `ERRORS.grafana.generate_drift` prints and the command exits 1 at `src/devops_cli/commands/grafana.py:553-560`. Do not change `ERRORS.grafana.generate_drift` or `MESSAGES.grafana.generate_check_passed`. The only command change is help text:

- In the docstring of `dashboards_generate` (`src/devops_cli/commands/grafana.py:528-533`), add: "With `--check`, an orphan generated file in the folder of `spec_file` also exits 1: a dashboard JSON file is generated when its `tags` include `generated`, and a rule file is generated when its name ends with `-rules.yaml`."
- In `HELP.grafana.generate_check` (`src/devops_cli/lang/en/help.py:1207-1209`), replace the text with: "Verify committed dashboards and rules match generated output without writing files. Also fails on a generated file in the spec folder that no table produces: a dashboard JSON file is generated when its `tags` include `generated`, and a rule file when its name ends with `-rules.yaml`."

The help test reads `devops grafana dashboards generate --help`, joins its output words with single spaces, and asserts both sentences of the rule.

## Rejected alternatives

- **Use only the `-rules.yaml` suffix.** Rejected because it finds orphan rule files and misses orphan dashboard JSON files. Proof: the reproduction folder after one table left holds `shop-orders.json` with `tags` `["sre", "service", "generated"]` and `shop-orders-rules.yaml`; suffix matching selects only the rule file, while the planned tag plus suffix rule selects both. `RULES_SUFFIX` is `-rules.yaml` at `src/devops_cli/grafana/service_dashboard.py:79`; `DASHBOARD_SUFFIX` is `.json` at `:78`.
- **Add a new annotation or tag to both outputs, and use it for the rule.** Rejected because the rule YAML has no tag or annotation field: `burn_rate_rules_yaml` at `src/devops_cli/grafana/service_dashboard.py:775-777` serializes only the groups and rules of `burn_rate_rules(spec)`, and `expected_outputs` at `:1364` writes that text with no metadata. A new mark also needs a template change and a migration of existing dashboards, which already carry `generated` from `_TAGS` at `:157`.
- **Report every `.json` file in the folder that is not an expected path.** Rejected because the folder holds hand-kept dashboards without the generator mark. Proof: the census over `k8s/devops/dashboards/*.json` found 7 dashboard JSON files and 0 with `generated` in `tags`; this rule would report all 7 as orphans. The issue also says the folder of an environment repository holds upstream copies.
- **Write a manifest file of expected outputs and compare the folder with it.** Rejected because it adds a new tracked state file and a migration for existing folders, while `expected_outputs` already gives the expected paths and the existing template marks identify generated outputs. No manifest exists in `src/devops_cli/grafana/service_dashboard.py` (`git grep -n manifest src/devops_cli/grafana/service_dashboard.py` prints no line), and `git ls-files | grep -c -- '-rules.yaml$'` printed 0 rule files in this repository.

## Risks / Trade-offs

- A hand-kept Prometheus rule file whose name ends with `-rules.yaml` in the spec folder is reported as an orphan generated rule file. The issue chooses the suffix rule and the help text states it. Mitigation: keep hand-kept rules under another name or in another folder.
- A generated dashboard file that is corrupted until it is no longer valid JSON, and whose table has left the spec file, is not reported as an orphan. When its table is still in the spec file, the drift comparison reports it because the expected content differs. The help text states that the tag identifies a generated dashboard.
- The folder scan reads every `.json` file in the spec folder once. Dashboard folders hold small files, and the standard library JSON reader needs no new dependency.
- Only `devops grafana dashboards generate --check` calls `check_dashboards` (`git grep -n check_dashboards src tests` printed the import at `src/devops_cli/commands/grafana.py:542` and the call at `:553`), so no other caller sees the new return paths.

## Open questions

- Whether the environment repository's dashboard folder holds a hand-kept rule file whose name ends with `-rules.yaml`. This checkout holds no copy of that folder and the issue says it holds upstream copies too. If one exists, the check reports it, as the chosen suffix rule states in the help text.
