# grafana-dashboard-lint Specification

## Purpose
How `devops grafana dashboards lint` checks the queries of the panels of a Grafana dashboard before the dashboard reaches a server: which targets it reads, and which query it refuses.

## Requirements

### Requirement: The linter checks an expression target by its expression
For a target whose datasource type is `__expr__`, the linter SHALL read the query from `expression`, not from `expr`. It SHALL report an empty expression as `Panel target has an empty query`, and it SHALL NOT validate the expression as PromQL. A dashboard that the builders make SHALL have no `expression` key.

#### Scenario: A filled expression
- **WHEN** a panel has two Prometheus targets and a target of datasource type `__expr__` with the expression `$A + $B * 10`
- **THEN** the linter reports no error

#### Scenario: An empty expression
- **WHEN** a target of datasource type `__expr__` has an empty expression
- **THEN** the linter reports the error `Panel target has an empty query`

### Requirement: Lint and sync read the environment and the product dashboard folders by default
With no path, `devops grafana dashboards lint` SHALL lint the JSON files of `monitoring/dashboards` of the environment tree and of `k8s/devops/dashboards` in one run, so that a uid that two folders share is an error. It SHALL take one or more paths, and SHALL exit 1 and name a path that does not exist. With no `--dir`, `devops grafana dashboards sync` SHALL sync the JSON files of both folders. A tree with no `monitoring/dashboards` SHALL stop either command.

#### Scenario: Lint with no path
- **WHEN** `devops grafana dashboards lint --json --k8s-dir <tree>` runs in a checkout of devops-cli
- **THEN** the report names each JSON file of `monitoring/dashboards` of the tree and of `k8s/devops/dashboards`

#### Scenario: Sync with no folder
- **WHEN** `devops grafana dashboards sync --k8s-dir <tree>` runs against a Grafana double that accepts each save
- **THEN** it saves one dashboard for each JSON file of both folders, with the uid of the file

#### Scenario: A tree with no dashboard folder
- **WHEN** `devops grafana dashboards sync --dry-run` runs on a tree with no `monitoring/dashboards`
- **THEN** it exits non-zero and names the folder and `--k8s-dir`

### Requirement: A target with no refId gets the id that Grafana gives it
The linter SHALL give each target that states no refId the id that Grafana gives it when it loads the panel: the first id in the order A to Z, then AA, AB and so on, that no target of the panel holds. The linter SHALL report a duplicate refId only when two targets of a panel hold the same id after that step.

#### Scenario: Two targets with no refId are no duplicates
- **WHEN** The linter reads a panel with two targets that state no refId.
- **THEN** It reports no "Duplicate target refId" error, because the targets get the ids A and B.

#### Scenario: A stated id is skipped
- **WHEN** The linter reads a panel whose first target states no refId and whose second target states `A`.
- **THEN** The first target gets the id B, and the linter reports no duplicate.

#### Scenario: Two stated ids stay duplicates
- **WHEN** The linter reads a panel with two targets that state `A` and a third that states none.
- **THEN** It reports one error "Duplicate target refId 'A'; a series will be dropped".

### Requirement: Range variable rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target uses `$__range` and is not instant, except in a range window that `@ end()` or `@ start()` pins to one end of the query range.

#### Scenario: Range variable in a graph target
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable` runs on a fixture dashboard whose `timeseries` Prometheus target uses `$__range` and is not instant
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `$__rate_interval` gives no issue

#### Scenario: A window pinned to the end of the range
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k pinned_to_its_end` runs on a fixture time series whose target ranks its entities with `sum_over_time((x)[$__range:$__interval] @ end())`
- **THEN** the report holds no range variable error

### Requirement: Range variable off a graph panel
The linter MUST NOT report a range variable error for a `stat`, `table`, `gauge` or `heatmap` panel.

#### Scenario: Range variable in a stat panel
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable_stat` runs on a fixture dashboard whose `stat` Prometheus target uses `$__range`
- **THEN** the test passes and the report holds no issue for that panel

### Requirement: Fixed window rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target has a rate, irate, increase or delta window that is not `[$__rate_interval]` or `[$__interval]`.

#### Scenario: Fixed rate window
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k fixed_window` runs on a fixture target that uses `rate(http_requests_total[5m])`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `[$__rate_interval]` gives no issue

### Requirement: Constant zero fallback rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target contains `or vector(0)`.

#### Scenario: Constant zero fallback
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k vector_zero` runs on a fixture target that ends with `or vector(0)`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target without the fallback gives no issue

### Requirement: Unbounded label rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target groups by, or shows in its legend, one of the ten labels of `CONST_GRAFANA_UNBOUNDED_LABELS` and holds no positive matcher for that label.

#### Scenario: Unbounded pod label
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k unbounded_label` runs on a fixture target that groups by `pod` and holds no `pod` matcher
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `pod=~"$pod"` gives no issue, and a label outside the ten gives no issue

### Requirement: Histogram count on a seconds axis
The linter SHALL report an error when a Prometheus target expression contains `histogram_count`, the panel unit is `s` or `ms`, and no field override names the target refId.

#### Scenario: Histogram count on a seconds panel
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k histogram_count_unit` runs on a fixture panel with unit `s` and a target that contains `histogram_count`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and a field override for that refId with unit `short` gives no issue

### Requirement: Panels in collapsed rows
The linter SHALL check each panel inside a collapsed row and count it in `panel_count`.

#### Scenario: Defect in a collapsed row
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k collapsed_row` runs on a fixture dashboard whose collapsed row holds a panel with a lint defect
- **THEN** the test passes and the report names the defect with the dashboard, the panel and the refId, and `panel_count` includes the nested panel

### Requirement: Product dashboards lint clean
Each dashboard JSON file under `k8s/devops/dashboards/` MUST lint clean with no per-file and no per-rule exemption.

#### Scenario: Product dashboard lint test
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k test_repository_dashboards_lint_clean` runs over each dashboard JSON file under `k8s/devops/dashboards/`
- **THEN** the test passes for every file, and no fixed rate or increase window remains

### Requirement: Dashboard test runtime
The new rules SHALL add less than 2 s to the dashboard test run.

#### Scenario: Dashboard lint runtime
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py --durations=0` runs
- **THEN** the lint test of the product dashboards reports a duration under 2 s

### Requirement: Dashboard rules documentation
The dashboard section of `k8s/README.md` SHALL name each of the five rules and the ten unbounded labels.

#### Scenario: Rules in the k8s README
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k rules_documented` runs
- **THEN** the test passes and the dashboard section of `k8s/README.md` names the five rules and the ten labels

### Requirement: The linter checks GitHub data source targets and Workflow_Runs bounds
For a target whose datasource type is `grafana-github-datasource`, the linter SHALL require a non-empty `queryType`, SHALL NOT report `"Panel target has an empty query"`, SHALL NOT validate `expr` as PromQL, and for `queryType == "Workflow_Runs"` SHALL require a panel `timeFrom` of 7 days or less.

#### Scenario: Valid GitHub target, missing queryType, and unbounded Workflow_Runs
- **WHEN** `devops grafana dashboards lint` inspects a `grafana-github-datasource` target with `Releases`, a target with empty `queryType`, and a `Workflow_Runs` target whose panel has no `timeFrom`
- **THEN** the `Releases` target produces no error, the empty `queryType` target reports an error naming the panel and missing query type, and the unbounded `Workflow_Runs` target reports an error naming the panel and bound

### Requirement: Sentence-case panel title rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when any visualisation or row panel title uses Title Case, while permitting capitals on the first word, acronyms, unit symbols, and proper names.

#### Scenario: Title Case panel and row titles warn
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation or row panel titled `CPU Usage`
- **THEN** it returns a warning naming `CPU Usage`

#### Scenario: Allowed capitals pass
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a panel titled `Requests to GitHub API in MB`
- **THEN** it returns no title warning for that panel

### Requirement: Visualisation panel description rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when a visualisation panel has no description, and SHALL exempt row panels and upstream copies.

#### Scenario: Visualisation panel without description warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation panel titled `CPU usage` with no description
- **THEN** it returns a warning naming `CPU usage`

#### Scenario: Row panels and upstream copies are exempt
- **WHEN** `lint_dashboard` runs on a row panel with no description or an upstream copy with a Title Case panel and no description
- **THEN** it returns no title or description warning for those panels

### Requirement: Folder structure rule
For non-upstream dashboards, the dashboard linter SHALL report a warning for each of these: a `refresh` faster than 1 minute, a `timezone` other than `utc`, an empty `description`, no `tags`, no link of the type `dashboards` that has `tags`, and a link of the type `link` whose `url` starts with `/d/`. It SHALL report nothing for an upstream copy.

#### Scenario: A dashboard with the structure has no finding
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with a description, tags, the timezone `utc`, the refresh `1m` and one `dashboards` link with tags
- **THEN** it returns no dashboard-level warning

#### Scenario: A dashboard that breaks the structure warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with the refresh `10s`, the timezone `browser`, no description, no tags and no link
- **THEN** it returns one warning for each of the five parts

#### Scenario: A link to one dashboard warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard that has a link of the type `link` with the url `/d/pipeline`
- **THEN** it returns a warning that names the title of the link
