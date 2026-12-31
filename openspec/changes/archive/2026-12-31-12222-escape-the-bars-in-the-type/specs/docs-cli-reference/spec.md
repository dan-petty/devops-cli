# Spec Delta

## ADDED Requirements

### Requirement: Parameter table cells escape their bars
`DocGenerator._append_params_tables` SHALL pass each cell of the argument table and each cell of the option table through `_cell()`, so no cell of a generated command page holds an unescaped `|`. A row of such a table SHALL keep its default and its description after GitHub Flavored Markdown splits the row, also when the type names a list of choices.

#### Scenario: The option row of a choice parameter holds four cells
- **WHEN** a test renders the options table of a parameter whose type is `choice (json|table|yaml|yml)`, whose default is `table` and whose description is `Output format type (json, table, yaml, yml).`, and parses the table with the `table` rule of `markdown-it-py`
- **THEN** the row holds four cells, the second cell holds the type `choice (json|table|yaml|yml)` and the last cell holds the full description

#### Scenario: The argument row of a choice parameter holds four cells
- **WHEN** a test renders the argument table of an argument whose type is `choice (json|table|yaml|yml)` and whose description is `Output format type (json, table, yaml, yml).`, and parses the table with the `table` rule of `markdown-it-py`
- **THEN** the row holds four cells, the second cell holds the type `choice (json|table|yaml|yml)` and the last cell holds the full description

### Requirement: No command page table row holds more cells than its heading
Each table row below `docs/commands/` SHALL hold no more cells than the heading of its table, so the published command pages keep every cell of an option row.

#### Scenario: A scan finds no row with more cells than its heading
- **WHEN** a test writes every command page that `devops docs generate` builds into a temporary directory, scans the tables of each page and counts the cells of a row on its unescaped bars
- **THEN** the count of rows that hold more cells than the heading of their table is zero

#### Scenario: The scan fails on a row with an unescaped bar
- **WHEN** the same test scans a fixture page whose type cell is `choice (json|table|yaml|yml)` with no escape
- **THEN** the scan reports that row as one that holds more cells than the heading of its table
