# Delta for service-dashboard-template

## ADDED Requirements

### Requirement: A generated file is identified by its dashboard tag or rule-file suffix

A dashboard JSON file in the folder of the spec file SHALL be generated when its `tags` list includes `generated`. A rule file SHALL be generated when its name ends with `-rules.yaml`. A file that is not valid JSON, is not a JSON object, or has no `tags` list SHALL NOT be a generated dashboard.

#### Scenario: The outputs of a spec table identify themselves as generated

- **WHEN** `write_dashboards` writes `<uid>.json` and `<uid>-rules.yaml` for a table
- **THEN** the dashboard JSON file has `generated` in its `tags` list and the rule file name ends with `-rules.yaml`

#### Scenario: A hand-kept dashboard has no generated mark

- **WHEN** a dashboard JSON file in the same folder has a `tags` list without `generated`
- **THEN** that file is not a generated file

### Requirement: The check returns each orphan generated file

`check_dashboards` SHALL return each generated file in the folder of the spec file that no `[[service]]` table of the spec file produces, together with the expected files that are missing or differ from generated output.

#### Scenario: A table leaves the spec file

- **WHEN** a test builds a folder from a spec file with 2 `[[service]]` tables, writes their generated files, removes one table from the spec file, and calls `check_dashboards` on the spec file
- **THEN** `check_dashboards` returns the `<uid>.json` and `<uid>-rules.yaml` files of the removed table

#### Scenario: The folder holds only expected and hand-kept files

- **WHEN** the folder holds the expected output of each `[[service]]` table and a hand-kept dashboard JSON file with no `generated` tag
- **THEN** `check_dashboards` returns no orphan generated file

### Requirement: The check command fails on an orphan generated file

`devops grafana dashboards generate --check` SHALL exit 1 and name each orphan generated file in its output, and SHALL exit 0 when the folder holds no orphan generated file.

#### Scenario: The command runs with and without orphan files

- **WHEN** a test runs `devops grafana dashboards generate --check <spec_file>` on the folder with the 2 orphan files of a removed table, then removes both files and runs the command again
- **THEN** the first run exits 1 and prints both orphan paths, and the second run exits 0

### Requirement: The check ignores a hand-kept dashboard

`check_dashboards` SHALL NOT return a dashboard JSON file in the folder of the spec file that has no `generated` value in its `tags`.

#### Scenario: A hand-kept dashboard shares the folder

- **WHEN** a hand-kept dashboard JSON file in the folder of the spec file has a `tags` list without `generated`
- **THEN** `check_dashboards` does not return that file

### Requirement: The command help states the generated-file rule

The help text of `devops grafana dashboards generate` SHALL state that a dashboard file is generated when its `tags` include `generated` and a rule file is generated when its name ends with `-rules.yaml`.

#### Scenario: The help text is read

- **WHEN** a test runs `devops grafana dashboards generate --help`
- **THEN** the output states that a dashboard file is generated when its `tags` include `generated` and a rule file is generated when its name ends with `-rules.yaml`
